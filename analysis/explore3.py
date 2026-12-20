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

AS_OF = pd.Timestamp('2026-12-09')

print("=== razorpay settlement vs payment details ===")
rp_pay = rp.set_index('id')
rpay = rset[rset.type=='payment'].copy()
print("payment rows in settlements:", len(rpay), "unique entity:", rpay.entity_id.nunique())
# duplicates across batches
dups = rpay.entity_id.value_counts()
print("entity in multiple settlement rows:", dups[dups>1].to_dict())
# entity not in payments file
not_in = rpay[~rpay.entity_id.isin(rp_pay.index)]
print("settlement payment entities not in payments file:", len(not_in))
print(not_in.head(10).to_string())
# amount/fee/tax comparison
m = rpay.join(rp_pay[['amount','fee','tax','status','order_receipt']], on='entity_id')
bad = m[(m.amount_x!=m.amount_y) | (m.fee!=m.fee_y if 'fee_y' in m else False)]
print("amount mismatch settle vs pay:", (m.amount!=m['amount']).sum() if 'amount' in m else 'n/a')
m2 = rpay.merge(rp_pay[['amount','fee','tax','status','order_receipt']], left_on='entity_id', right_index=True, suffixes=('_s','_p'))
print("rows merged:", len(m2))
print("amount diffs:", (m2.amount_s!=m2.amount_p).sum())
print("fee diffs:", (m2.fee_s!=m2.fee_p).sum())
print("tax diffs:", (m2.tax_s!=m2.tax_p).sum())
print("statuses of settled payments:", m2.status.value_counts().to_dict())
# captured payments not settled
captured = set(rp[rp.status=='captured'].id)
settled_ents = set(rpay.entity_id)
unsettled = captured - settled_ents
print("captured NOT in any settlement:", len(unsettled))
for pid in unsettled:
    row = rp[rp.id==pid].iloc[0]
    print(f"   {pid} order={row.order_receipt} amt={row.amount/100:.2f} created={datetime.utcfromtimestamp(row.created_at)}")

print("\n=== cashfree settlement vs payment ===")
cf_pay = cf.set_index('cf_payment_id')
cpay = cset[cset.transfer_type=='PAYMENT'].copy()
print("payment rows:", len(cpay), "unique:", cpay.reference_id.nunique())
d2 = cpay.reference_id.value_counts()
print("dup refs:", d2[d2>1].to_dict())
m3 = cpay.merge(cf_pay[['payment_amount','payment_status','service_charge','service_tax','order_id']], left_on='reference_id', right_index=True, suffixes=('_s','_p'))
print("merged:", len(m3))
print("amount diffs:", (m3.amount.round(2)!=m3.payment_amount.round(2)).sum())
print("charge diffs:", (m3.service_charge.round(2)!=m3.service_charge_p.round(2)).sum() if 'service_charge_p' in m3 else (m3.service_charge.round(2)!=m3.payment_service_charge.round(2)).sum() if 'payment_service_charge' in m3 else 'check cols')
print(m3.columns.tolist())
succ = set(cf[cf.payment_status=='SUCCESS'].cf_payment_id.astype(str))
settled_cf = set(cpay.reference_id.astype(str))
print("SUCCESS not settled:", succ - settled_cf)
for pid in succ - settled_cf:
    row = cf[cf.cf_payment_id.astype(str)==pid].iloc[0]
    print(f"   {pid} order={row.order_id} amt={row.payment_amount} time={row.payment_time} status={row.payment_status}")

print("\n=== refunds in settlements ===")
rref = rset[rset.type=='refund']
cref = cset[cset.transfer_type=='REFUND']
print("rp refund rows:", len(rref), "cf refund rows:", len(cref))
proc = refunds[refunds.status=='processed']
print("processed refunds:", len(proc))
rp_proc = proc[proc.gateway=='razorpay']; cf_proc = proc[proc.gateway=='cashfree']
print("rp processed:", len(rp_proc), "cf processed:", len(cf_proc))
print("rp processed not in settlement:", set(rp_proc.refund_id)-set(rref.entity_id))
print("rp settlement refund not in processed:", set(rref.entity_id)-set(rp_proc.refund_id))
print("cf processed not in settlement:", set(cf_proc.refund_id.astype(str))-set(cref.reference_id.astype(str)))
print("cf settlement refund not in processed:", set(cref.reference_id.astype(str))-set(cf_proc.refund_id.astype(str)))
# failed refunds in settlements?
failed = refunds[refunds.status=='failed']
print("failed refunds in rp settlement:", set(failed[failed.gateway=='razorpay'].refund_id)&set(rref.entity_id))
print("failed refunds in cf settlement:", set(failed[failed.gateway=='cashfree'].refund_id.astype(str))&set(cref.reference_id.astype(str)))
# refund amounts vs settlement
mm = rref.merge(refunds[['refund_id','amount','order_id']], left_on='entity_id', right_on='refund_id')
print("rp refund amount diffs (paise vs rupees):", (mm.amount_x != mm.amount_y*100).sum())
mm2 = cref.merge(refunds.assign(refund_id=refunds.refund_id.astype(str))[['refund_id','amount','order_id']], left_on='reference_id', right_on='refund_id')
print("cf refund amount diffs:", (mm2.amount_x.round(2) != mm2.amount_y.round(2)).sum())

print("\n=== chargebacks in settlements ===")
radj = rset[rset.type=='adjustment']
print("rp adjustments:"); print(radj.to_string())
print("cb:"); print(cb.to_string())
print("cashfree ADJUSTMENT rows:", (cset.transfer_type=='ADJUSTMENT').sum())

print("\n=== settlement fee/tax vs payment fee/tax (razorpay) ===")
bad_fee = m2[(m2.fee_s!=m2.fee_p)|(m2.tax_s!=m2.tax_p)]
print("fee/tax mismatch rows:", len(bad_fee))
print(bad_fee[['entity_id','fee_s','fee_p','tax_s','tax_p','amount_s','order_receipt']].head(20).to_string())

print("\n=== COD deep dive ===")
codm = orders[orders.payment_method=='cod'].copy()
print("cod_collected vs order total:")
mg = cod.merge(codm[['order_id','total','delivered_at','financial_status']], on='order_id', how='left')
print("cod rows with no matching cod order:", mg.total.isna().sum())
bad_tot = mg[mg.total.notna() & ((mg.cod_collected - mg.total).abs()>0.005)]
print("cod_collected != order total:", len(bad_tot))
print(bad_tot[['order_id','cod_collected','total','remitted_amount']].to_string())
# remitted > collected?
print("remitted > collected:", (mg.remitted_amount>mg.cod_collected).sum())
# overdue: no remittance row
delivered = codm.copy()
delivered['delivered_dt'] = pd.to_datetime(delivered.delivered_at)
delivered['due'] = delivered.delivered_dt + pd.Timedelta(days=10)
no_rem = delivered[~delivered.order_id.isin(cod.order_id)]
overdue = no_rem[no_rem.due < AS_OF]
notdue = no_rem[no_rem.due >= AS_OF]
print(f"no remittance row: {len(no_rem)}, OVERDUE (due < {AS_OF.date()}): {len(overdue)}, still within window: {len(notdue)}")
print("overdue total value:", overdue.total.sum())
print(overdue[['order_id','delivered_at','total']].head(40).to_string())
# boundary: due exactly on 12-09?
print("due == 2026-12-09:", (no_rem.due.dt.date==AS_OF.date()).sum())
print("due == 2026-12-10:", (no_rem.due.dt.date==pd.Timestamp('2026-12-10').date()).sum())
# remitted rows where remittance_date < delivered?
mgb = mg[mg.remittance_date.notna()]
mgb2 = mgb.copy(); mgb2['rd']=pd.to_datetime(mgb2.remittance_date); mgb2['dd']=pd.to_datetime(mgb2.delivered_at)
print("remittance before delivery:", (mgb2.rd < mgb2.dd).sum())
# overdue WITH remittance row but late? remittance_date > delivered+10
late = mgb2[mgb2.rd > mgb2.dd + pd.Timedelta(days=10)]
print("remitted but LATE (>10d):", len(late))
print(late[['order_id','delivered_at','remittance_date','cod_collected','remitted_amount']].head(30).to_string())

print("\n=== store total formula check ===")
calc = orders.subtotal - orders.discount + orders.shipping
print("total mismatches:", ((calc-orders.total).abs()>0.005).sum())

print("\n=== gateway field vs actual payment gateway ===")
rp_orders = set(rp[rp.status=='captured'].order_receipt)
cf_orders = set(cf[cf.payment_status=='SUCCESS'].order_id)
pre = orders[orders.payment_method=='prepaid']
wrong = pre[((pre.gateway=='razorpay') & (pre.order_id.isin(cf_orders))) | ((pre.gateway=='cashfree') & (pre.order_id.isin(rp_orders)))]
print("gateway field mismatch:", len(wrong))
print(wrong[['order_id','gateway']].to_string())
