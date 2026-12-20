import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

D = Path('/home/user/uploads')
orders = pd.read_csv(D/'store_orders.csv')
rp = pd.read_csv(D/'razorpay_payments.csv')
cf = pd.read_csv(D/'cashfree_payments.csv')
refunds = pd.read_csv(D/'refunds.csv')
cb = pd.read_csv(D/'chargebacks.csv')
rset = pd.read_csv(D/'razorpay_settlements.csv')
cset = pd.read_csv(D/'cashfree_settlements.csv')
cod = pd.read_csv(D/'cod_remittances.csv')
bank = pd.read_csv(D/'bank_statement.csv')

order_ids = set(orders.order_id)

print("=== ORPHAN PAYMENTS ===")
rp_orph = rp[~rp.order_receipt.isin(order_ids)]
cf_orph = cf[~cf.order_id.isin(order_ids)]
print("razorpay orphans:", len(rp_orph)); print(rp_orph.to_string())
print("cashfree orphans:", len(cf_orph)); print(cf_orph.to_string())

print("\n=== 'none' payment_method orders ===")
none_ = orders[orders.payment_method=='none']
print(none_.financial_status.value_counts())
print(none_.head(5).to_string())

print("\n=== store status vs captures detail ===")
rpc = rp[rp.status=='captured'].set_index('order_receipt')
cfc = cf[cf.payment_status=='SUCCESS'].set_index('order_id')
rpf = rp[rp.status=='failed'].groupby('order_receipt').size()
cff = cf[cf.payment_status=='FAILED'].groupby('order_id').size()

prepaid = orders[orders.payment_method=='prepaid']
missing = prepaid[(prepaid.financial_status=='paid')]
missing = missing[~missing.order_id.isin(set(rpc.index)|set(cfc.index))]
print("PAID but no capture — do they have failed attempts?")
for _, row in missing.iterrows():
    o = row.order_id
    print(f"  {o} total={row.total} gateway={row.gateway} failed_rp={rpf.get(o,0)} failed_cf={cff.get(o,0)}")

print("\n=== pending prepaid orders ===")
pend = prepaid[prepaid.financial_status=='pending']
print(len(pend))
has_cap = pend[pend.order_id.isin(set(rpc.index)|set(cfc.index))]
print("pending but has capture:", len(has_cap)); print(has_cap[['order_id','total','gateway','financial_status']].to_string())

print("\n=== refunded/partially_refunded orders ===")
ref_orders = orders[orders.financial_status.isin(['refunded','partially_refunded'])]
print(len(ref_orders))
# do they have processed refunds?
proc_refunds = refunds[refunds.status=='processed']
print("refunds on those orders:", proc_refunds.order_id.isin(ref_orders.order_id).sum(), "of", len(proc_refunds))
# refunded orders WITHOUT processed refund
no_ref = ref_orders[~ref_orders.order_id.isin(proc_refunds.order_id)]
print("refunded store status but no processed refund:")
print(no_ref[['order_id','financial_status','total','gateway']].to_string())
# processed refunds whose store status is paid (not refunded)
refunded_orders_set = set(ref_orders.order_id)
orphan_refunds = proc_refunds[~proc_refunds.order_id.isin(refunded_orders_set)]
print("\nprocessed refunds but store not refunded:", len(orphan_refunds))
print(orphan_refunds.to_string())

print("\n=== FAILED refunds ===")
print(refunds[refunds.status=='failed'].to_string())

print("\n=== SETTLEMENTS razorpay ===")
rset['net'] = rset.amount - rset.fee - rset.tax
batches = rset.groupby('settlement_id').agg(net=('net','sum'), utr=('utr','first'), settled_on=('settled_on','first'), n=('net','size'))
print("batches:", len(batches))
print(batches.head())
print("types:", rset.type.value_counts())

print("\n=== SETTLEMENTS cashfree ===")
cset['net'] = cset.amount - cset.service_charge - cset.service_tax
cbatches = cset.groupby('settlement_id').agg(net=('net','sum'), utr=('utr_no','first'), settled_on=('settlement_date','first'), n=('net','size'))
print("batches:", len(cbatches))
print("types:", cset.transfer_type.value_counts())

print("\n=== BANK NEFT credits ===")
credits = bank[bank.credit.notna()].copy()
neft = credits[credits.narration.str.startswith('NEFT/')].copy()
neft['utr'] = neft.narration.str.split('/').str[1]
print("NEFT:", len(neft), "unique utr:", neft.utr.nunique())
set_utrs = set(batches.utr) | set(cbatches.utr)
print("settlement utrs:", len(set_utrs))
print("NEFT utrs not in settlements:", sorted(set(neft.utr) - set_utrs))
print("settlement utrs not in NEFT:", sorted(set_utrs - set(neft.utr)))

# amount comparison for matched utrs
print("\n=== UTR amount comparison ===")
neft_amt = neft.set_index('utr')['credit']
allb = pd.concat([
    batches[['net','utr']].assign(gw='razorpay'),
    cbatches[['net','utr']].assign(gw='cashfree')
])
for _, r in allb.iterrows():
    u = r.utr
    if u in neft_amt.index:
        bank_amt = float(neft_amt[u])
        if abs(bank_amt - r.net) > 0.005:
            print(f"  MISMATCH {r.gw} {u}: settlement_net={r.net:.2f} bank={bank_amt:.2f} diff={r.net-bank_amt:.2f}")
    else:
        print(f"  NO BANK CREDIT {r.gw} {u}: net={r.net:.2f} settled_on={r.setted_on if 'setted_on' in r else ''}")

print("\n=== IMPS COD credits vs remittance refs ===")
imps = credits[credits.narration.str.startswith('IMPS/')].copy()
imps['ref'] = imps.narration.str.split('/').str[1]
cod_refs = set(cod.remittance_ref)
print("IMPS:", len(imps), "unique refs:", imps.ref.nunique(), "cod refs:", len(cod_refs))
print("IMPS refs not in cod:", sorted(set(imps.ref) - cod_refs)[:20])
print("cod refs not in IMPS:", sorted(cod_refs - set(imps.ref))[:20])
# amounts
cod_ref_amt = cod.groupby('remittance_ref')['remitted_amount'].sum()
for ref, amt in cod_ref_amt.items():
    m = imps[imps.ref==ref]
    if len(m)==0:
        print(f"  NO BANK: {ref} amount={amt}")
    else:
        b = m.credit.sum()
        if abs(b-amt)>0.005:
            print(f"  AMT MISMATCH {ref}: cod={amt} bank={b}")
# duplicate IMPS for same ref?
d = imps.ref.value_counts()
print("IMPS dup refs:", d[d>1].to_dict())
# IMPS amounts not matching any cod ref amount
print("\nIMPS amounts vs cod:")
for _, r in imps.iterrows():
    if r.ref in cod_ref_amt.index:
        if abs(float(r.credit) - float(cod_ref_amt[r.ref]))>0.005:
            print(f"  {r.ref}: bank={r.credit} cod_total={cod_ref_amt[r.ref]}")
