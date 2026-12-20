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

print("=== payments file time range (razorpay, UTC) ===")
rp['dt'] = pd.to_datetime(rp.created_at, unit='s', utc=True)
print(rp.dt.min(), "->", rp.dt.max())
print("captured min/max:", rp[rp.status=='captured'].dt.min(), rp[rp.status=='captured'].dt.max())

print("\n=== the 22 settlement entities not in payments file ===")
rp_ids = set(rp.id)
rpay = rset[rset.type=='payment']
unknown = rpay[~rpay.entity_id.isin(rp_ids)]
print(unknown.to_string())
print("settlement ids:", unknown.settlement_id.value_counts().to_dict())
print("settled_on:", unknown.settled_on.value_counts().to_dict())

print("\n=== missing-capture orders detail ===")
rpc = set(rp[rp.status=='captured'].order_receipt)
cfc = set(cf[cf.payment_status=='SUCCESS'].order_id)
prepaid = orders[orders.payment_method=='prepaid']
missing = prepaid[~prepaid.order_id.isin(rpc|cfc)].copy()
missing['created'] = pd.to_datetime(missing.created_at)
print(missing[['order_id','created_at','total','gateway','financial_status']].sort_values('created_at').to_string())

print("\n=== how many prepaid orders created 2026-11-01 00:00-05:00 IST ===")
early = prepaid[(prepaid.created_at >= '2026-11-01T00:00') & (prepaid.created_at < '2026-11-01T06:00')]
print(len(early), early[['order_id','created_at','total','gateway']].to_string())

print("\n=== can unknown settlement amounts match missing orders? ===")
miss_amt = set((missing.total.round(2)*100).astype(int))
unk_amt = set(unknown.amount.tolist())
print("missing order totals (paise):", sorted(miss_amt))
print("unknown settlement amounts:", sorted(unk_amt))
print("intersection:", sorted(miss_amt & unk_amt))

print("\n=== failed-attempt orders: any settled payment of same amount? ===")
for oid in ['PG104737','PG102554','PG102851','PG100439','PG101724']:
    tot = float(orders[orders.order_id==oid].total.iloc[0])
    print(oid, "total", tot, "-> paise", int(tot*100), "in unknown:", int(tot*100) in unk_amt)
    # failed attempt rows
    f = rp[rp.order_receipt==oid]
    print("   rp rows:", f[['id','status','amount','created_at']].to_string() if len(f) else "none")
    f2 = cf[cf.order_id==oid]
    print("   cf rows:", f2[['cf_payment_id','payment_status','payment_amount','payment_time']].to_string() if len(f2) else "none")

print("\n=== FIX: rest of settlement checks ===")
m2 = rpay.merge(rp.set_index('id')[['amount','fee','tax','status','order_receipt']], left_on='entity_id', right_index=True, suffixes=('_s','_p'))
print("merged:", len(m2), "amount diffs:", (m2.amount_s!=m2.amount_p).sum(), "fee diffs:", (m2.fee_s!=m2.fee_p).sum(), "tax diffs:", (m2.tax_s!=m2.tax_p).sum())
print("statuses:", m2.status.value_counts().to_dict())
captured = set(rp[rp.status=='captured'].id)
unsettled = captured - set(rpay.entity_id)
print("captured NOT settled:", len(unsettled))
for pid in sorted(unsettled):
    row = rp[rp.id==pid].iloc[0]
    print(f"   {pid} order={row.order_receipt} amt={row.amount/100:.2f} {row.dt} status={row.status}")

print("\n=== cashfree ===")
cf2 = cf.copy(); cf2['cf_payment_id']=cf2.cf_payment_id.astype(str)
cpay = cset[cset.transfer_type=='PAYMENT'].copy(); cpay['reference_id']=cpay.reference_id.astype(str)
m3 = cpay.merge(cf2.set_index('cf_payment_id')[['payment_amount','payment_status','service_charge','service_tax','order_id','payment_time']], left_on='reference_id', right_index=True, suffixes=('_s','_p'))
print("merged:", len(m3), "amount diffs:", (m3.amount_s.round(2)!=m3.payment_amount.round(2)).sum(),
      "charge diffs:", (m3.service_charge_s.round(2)!=m3.service_charge_p.round(2)).sum(),
      "tax diffs:", (m3.service_tax_s.round(2)!=m3.service_tax_p.round(2)).sum())
succ = set(cf2[cf2.payment_status=='SUCCESS'].cf_payment_id)
print("SUCCESS not settled:", sorted(succ - set(cpay.reference_id)))
for pid in sorted(succ - set(cpay.reference_id)):
    row = cf2[cf2.cf_payment_id==pid].iloc[0]
    print(f"   {pid} order={row.order_id} amt={row.payment_amount} time={row.payment_time}")
print("settlement PAYMENT not in SUCCESS:", sorted(set(cpay.reference_id) - succ))
# FAILED payments appearing in settlements?
failed_cf = set(cf2[cf2.payment_status=='FAILED'].cf_payment_id)
print("FAILED in settlements:", sorted(failed_cf & set(cpay.reference_id)))
failed_rp = set(rp[rp.status=='failed'].id)
print("FAILED rp in settlements:", sorted(failed_rp & set(rpay.entity_id)))

print("\n=== refunds in settlements ===")
rref = rset[rset.type=='refund']; cref = cset[cset.transfer_type=='REFUND'].copy()
cref['reference_id']=cref.reference_id.astype(str)
proc = refunds[refunds.status=='processed'].copy(); proc['refund_id']=proc.refund_id.astype(str)
rp_proc = proc[proc.gateway=='razorpay']; cf_proc = proc[proc.gateway=='cashfree']
print("rp processed not settled:", set(rp_proc.refund_id)-set(rref.entity_id))
print("rp settled refund not processed:", set(rref.entity_id)-set(rp_proc.refund_id))
print("cf processed not settled:", set(cf_proc.refund_id)-set(cref.reference_id))
print("cf settled not processed:", set(cref.reference_id)-set(cf_proc.refund_id))
failed = refunds[refunds.status=='failed'].copy(); failed['refund_id']=failed.refund_id.astype(str)
print("failed rp in settlements:", set(failed[failed.gateway=='razorpay'].refund_id)&set(rref.entity_id))
print("failed cf in settlements:", set(failed[failed.gateway=='cashfree'].refund_id)&set(cref.reference_id))
mm = rref.merge(refunds[['refund_id','amount']], left_on='entity_id', right_on='refund_id')
print("rp refund amt diffs (paise vs rupee):", (mm.amount_x != (mm.amount_y*100).round()).sum())
mm2 = cref.merge(proc[['refund_id','amount']], left_on='reference_id', right_on='refund_id')
print("cf refund amt diffs:", (mm2.amount_x.round(2) != mm2.amount_y.round(2)).sum())
# refund amount > payment amount?
pay_amt = pd.concat([
    rp[rp.status=='captured'].set_index('id')['amount'].div(100).rename('amt'),
    cf2[cf2.payment_status=='SUCCESS'].set_index('cf_payment_id')['payment_amount'].rename('amt')
])
for _, r in refunds.iterrows():
    key = str(r.payment_id)
    if key in pay_amt.index:
        if r.amount > pay_amt[key] + 0.005:
            print(f"REFUND> PAYMENT: {r.refund_id} {r.order_id} refund={r.amount} pay={pay_amt[key]} status={r.status}")
    else:
        print(f"REFUND payment not found: {r.refund_id} pay={r.payment_id} order={r.order_id} status={r.status}")

print("\n=== chargebacks ===")
radj = rset[rset.type=='adjustment']
print("rp adjustments:"); print(radj.to_string())
print("all disputes:"); print(cb.to_string())
print("cf ADJUSTMENT rows:", (cset.transfer_type=='ADJUSTMENT').sum())
# do adjustment entity ids match disputes?
print("adj entities in disputes:", set(radj.entity_id) & set(cb.dispute_id))
# dispute payments exist?
for _, d in cb.iterrows():
    exists = d.payment_id in rp_ids or str(d.payment_id) in set(cf2.cf_payment_id)
    print(f"  {d.dispute_id} pay={d.payment_id} gw={d.gateway} amt={d.amount} status={d.status} pay_exists={exists}")

print("\n=== COD deep dive ===")
codm = orders[orders.payment_method=='cod'].copy()
mg = cod.merge(codm[['order_id','total','delivered_at']], on='order_id', how='left')
print("cod rows w/o cod order:", mg.total.isna().sum())
bad_tot = mg[mg.total.notna() & ((mg.cod_collected - mg.total).abs()>0.005)]
print("cod_collected != total:", len(bad_tot)); print(bad_tot[['order_id','cod_collected','total','remitted_amount']].to_string())
print("remitted > collected:", (mg.remitted_amount>mg.cod_collected).sum())
codm['delivered_dt'] = pd.to_datetime(codm.delivered_at)
codm['due'] = codm.delivered_dt + pd.Timedelta(days=10)
no_rem = codm[~codm.order_id.isin(cod.order_id)]
AS_OF = pd.Timestamp('2026-12-09')
overdue = no_rem[no_rem.due < AS_OF]
print(f"no-rem rows: {len(no_rem)}, overdue(due<12-09): {len(overdue)}, value={overdue.total.sum():.2f}")
print("due==12-09:", (no_rem.due.dt.date==AS_OF.date()).sum(), " due==12-10:", (no_rem.due.dt.date==pd.Timestamp('2026-12-10').date()).sum())
# with remittance: late?
mgb = mg[mg.remittance_date.notna()].copy()
mgb['rd']=pd.to_datetime(mgb.remittance_date); mgb['dd']=pd.to_datetime(mgb.delivered_at)
late = mgb[mgb.rd > mgb.dd + pd.Timedelta(days=10)]
print("remitted LATE (>10d):", len(late))
print(late[['order_id','delivered_at','remittance_date','cod_collected','remitted_amount']].to_string())
# remitted but short already found: 5
# orders in cod file that are not cod payment method
print("cod file rows for non-cod orders:", (~mg.total.isna()).sum() - len(codm[codm.order_id.isin(cod.order_id)]))

print("\n=== store totals formula ===")
calc = orders.subtotal - orders.discount + orders.shipping
print("mismatches:", ((calc-orders.total).abs()>0.005).sum())

print("\n=== gateway field vs actual ===")
rp_orders = set(rp[rp.status=='captured'].order_receipt); cf_orders = set(cf[cf.payment_status=='SUCCESS'].order_id)
pre = orders[orders.payment_method=='prepaid']
wrong = pre[((pre.gateway=='razorpay') & (pre.order_id.isin(cf_orders))) | ((pre.gateway=='cashfree') & (pre.order_id.isin(rp_orders)))]
print("mismatch:", len(wrong)); print(wrong[['order_id','gateway']].to_string())
# prepaid with empty gateway?
print("prepaid with no gateway:", pre.gateway.isna().sum())
