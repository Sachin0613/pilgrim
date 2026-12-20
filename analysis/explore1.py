import pandas as pd
from pathlib import Path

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

print("=== ORDERS ===")
print("rows:", len(orders))
print(orders['payment_method'].value_counts())
print(orders['financial_status'].value_counts())
print(orders['gateway'].value_counts(dropna=False))
print(orders['delivery_status'].value_counts(dropna=False))
print("dup order_ids:", orders['order_id'].duplicated().sum())
print("created range:", orders['created_at'].min(), orders['created_at'].max())

print("\n=== RAZORPAY PAYMENTS ===")
print("rows:", len(rp), "dup ids:", rp['id'].duplicated().sum())
print(rp['status'].value_counts())
# captured per order
rpc = rp[rp.status=='captured']
g = rpc.groupby('order_receipt').size()
print("orders with >1 captured:", (g>1).sum())
print(g[g>1].head(20))

print("\n=== CASHFREE PAYMENTS ===")
print("rows:", len(cf), "dup ids:", cf['cf_payment_id'].duplicated().sum())
print(cf['payment_status'].value_counts())
cfc = cf[cf.payment_status=='SUCCESS']
g2 = cfc.groupby('order_id').size()
print("orders with >1 success:", (g2>1).sum())
print(g2[g2>1].head(20))

print("\n=== cross-gateway same order ===")
setA = set(rpc['order_receipt']); setB = set(cfc['order_id'])
both = setA & setB
print("orders with captures on BOTH gateways:", len(both), list(both)[:20])

print("\n=== ORDERS vs PAYMENTS ===")
prepaid = orders[orders.payment_method=='prepaid']
codm = orders[orders.payment_method=='cod']
none_ = orders[orders.payment_method=='none']
print("prepaid:", len(prepaid), "cod:", len(codm), "none:", len(none_))
paid_pre = prepaid[prepaid.financial_status=='paid']
# prepaid paid but no successful capture
cap_orders = setA | setB
missing = [o for o in paid_pre.order_id if o not in cap_orders]
print("prepaid+paid but NO capture:", len(missing), missing[:20])
# capture exists but store not paid
notpaid = [o for o in prepaid.order_id if prepaid.set_index('order_id').loc[o,'financial_status'] not in ('paid','refunded','partially_refunded') and o in cap_orders]
print("capture exists but store not paid-ish:", len(notpaid), notpaid[:20])
# amount mismatch
print("\n=== amount checks (prepaid paid, single capture) ===")
om = prepaid.set_index('order_id')
mism = []
for o in paid_pre.order_id:
    if o not in cap_orders: continue
    amt = 0
    if o in setA:
        amt += rpc[rpc.order_receipt==o]['amount'].sum()/100
    if o in setB:
        amt += cfc[cfc.order_id==o]['payment_amount'].sum()
    total = float(om.loc[o,'total'])
    if abs(amt-total) > 0.005:
        mism.append((o, total, amt))
print("amount mismatches:", len(mism), mism[:20])

print("\n=== COD ===")
print("cod orders:", len(codm))
print("cod rows:", len(cod), "dup awb:", cod['awb'].duplicated().sum())
print("cod_collected != remitted:", (cod.cod_collected != cod.remitted_amount).sum())
short = cod[cod.cod_collected != cod.remitted_amount]
print(short.head(20).to_string())
# delivered cod orders without remittance row
delivered = codm[(codm.delivery_status=='delivered')]
print("delivered cod:", len(delivered), "with rem row:", delivered.order_id.isin(cod.order_id).sum())
no_rem = delivered[~delivered.order_id.isin(cod.order_id)]
print("delivered cod NO remittance row:", len(no_rem))
print(no_rem[['order_id','delivered_at','total','fulfillment_status']].head(30).to_string())

print("\n=== REFUNDS ===")
print(refunds.status.value_counts())
print(refunds.head(10).to_string())

print("\n=== CHARGEBACKS ===")
print(cb.to_string())

print("\n=== BANK ===")
print("rows:", len(bank))
credits = bank[bank.credit.notna()]
print("credits:", len(credits))
import re
neft = credits[credits.narration.str.contains('NEFT', na=False)]
imps = credits[credits.narration.str.contains('IMPS', na=False)]
print("NEFT credits:", len(neft), "IMPS credits:", len(imps))
print("other credits:")
print(credits[~credits.narration.str.contains('NEFT|IMPS', na=False)].to_string())
