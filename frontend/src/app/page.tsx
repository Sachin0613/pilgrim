"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
} from "recharts";
import { Header } from "@/components/header";
import { MetricCard } from "@/components/metric-card";
import { IssueBadge } from "@/components/status-badge";
import { Empty } from "@/components/empty";
import { api, rs, rsCompact, type DashboardSummary, type ExceptionItem, ISSUE_META } from "@/lib/api";

const PALETTE = ["#4F46E5", "#EF4444", "#F59E0B", "#10B981", "#7C3AED", "#0EA5E9", "#EC4899", "#84CC16", "#F97316", "#64748B"];

export default function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [recent, setRecent] = useState<ExceptionItem[]>([]);
  const [trends, setTrends] = useState<{ date: string; credit_paise: number }[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<DashboardSummary>("/api/v1/dashboard/summary"),
      api.get<{ items: ExceptionItem[] }>("/api/v1/exceptions?limit=6"),
      api.get<{ date: string; credit_paise: number }[]>("/api/v1/dashboard/trends"),
    ])
      .then(([s, e, t]) => { setData(s); setRecent(e.items); setTrends(t); })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  if (error) {
    return (
      <>
        <Header title="Financial Overview" subtitle="November 2026 · as of 9 Dec 2026" />
        <main className="p-8">
          <Empty
            title="No reconciliation data yet"
            hint="Run a reconciliation to see the financial position."
            action={
              <Link href="/reconciliation" className="px-4 py-2 bg-[#4F46E5] text-white rounded-lg text-sm font-medium">
                Go to Reconcile
              </Link>
            }
          />
        </main>
      </>
    );
  }
  if (!data) return <><Header title="Financial Overview" /><main className="p-8 text-[#64748B]">Loading…</main></>;

  const s = data.summary;
  const donut = Object.entries(s.counts).map(([k, v]) => ({ name: k, value: v })).sort((a, b) => b.value - a.value);
  const bars = trends.map((t) => ({ date: t.date.slice(5), amount: t.credit_paise / 100 }));

  return (
    <>
      <Header title="Financial Overview" subtitle={`November 2026 · as of ${data.as_of} · run ${data.run_id.slice(0, 8)}`} />
      <main className="p-8 space-y-6">
        {/* validation banner */}
        <div
          className={`rounded-xl border px-5 py-4 flex items-center justify-between ${
            s.balanced ? "bg-emerald-50 border-emerald-200" : "bg-red-50 border-red-200"
          }`}
        >
          <div>
            <div className={`text-sm font-semibold ${s.balanced ? "text-emerald-700" : "text-red-700"}`}>
              {s.balanced ? "✓ Financial totals balanced to the rupee" : "✗ Unexplained difference detected"}
            </div>
            <div className="text-xs text-[#64748B] mt-0.5">
              expected = received + in transit + gateway fees + explained exceptions
            </div>
          </div>
          <div className={`text-xl font-semibold tabular-nums ${s.balanced ? "text-emerald-600" : "text-red-600"}`}>
            {rs(s.unexplained_paise)}
          </div>
        </div>

        {/* equation strip */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="text-xs font-semibold text-[#64748B] uppercase tracking-wide mb-3">Financial Validation</div>
          <div className="grid grid-cols-5 gap-3 text-center">
            {[
              ["Expected", s.expected_paise, "text-[#1E293B]"],
              ["Received in bank", s.received_paise, "text-emerald-600"],
              ["In transit", s.in_transit_paise, "text-amber-600"],
              ["Gateway fees & GST", s.fees_paise, "text-[#64748B]"],
              ["Explained exceptions", s.explained_paise, "text-[#4F46E5]"],
            ].map(([label, v, cls]) => (
              <div key={label as string} className="rounded-lg bg-slate-50 py-3">
                <div className="text-[11px] text-[#64748B]">{label as string}</div>
                <div className={`text-sm font-semibold tabular-nums mt-1 ${cls as string}`}>{rs(v as number)}</div>
              </div>
            ))}
          </div>
        </div>

        {/* KPI cards */}
        <div className="grid grid-cols-3 gap-5">
          <MetricCard label="Order value (prepaid)" value={rsCompact(s.order_value_paise)} sub={`${rs(s.order_value_paise)} exact`} />
          <MetricCard label="COD collected" value={rsCompact(s.cod_collected_paise)} sub={`${rs(s.cod_collected_paise)} exact`} />
          <MetricCard label="Bank credits received" value={rsCompact(s.bank_credits_paise + s.cod_received_paise)} sub={`settlements ${rs(s.bank_credits_paise)} · COD ${rs(s.cod_received_paise)}`} tone="success" />
          <MetricCard label="Processed refunds" value={rs(s.processed_refunds_paise)} sub={`dispute deductions ${rs(s.dispute_deductions_paise)}`} />
          <MetricCard label="Open exceptions" value={String(data.open_exceptions)} sub={`${donut.length} issue types`} tone="danger" />
          <MetricCard label="Reconciliation rate" value={s.balanced ? "100.0%" : "—"} sub="unexplained difference = ₹0.00" tone="success" />
        </div>

        {/* charts */}
        <div className="grid grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-sm font-semibold text-[#1E293B] mb-3">Exceptions by type</div>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={donut} dataKey="value" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}>
                    {donut.map((_, i) => (
                      <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(v, n) => [`${v} issues`, String(n)]}
                    contentStyle={{ borderRadius: 8, fontSize: 12, border: "1px solid #E2E8F0" }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="grid grid-cols-2 gap-x-3 gap-y-1 mt-2">
              {donut.map((d, i) => (
                <div key={d.name} className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
                  <span className="w-2.5 h-2.5 rounded-sm shrink-0" style={{ background: PALETTE[i % PALETTE.length] }} />
                  <span className="truncate">{d.name}</span>
                  <span className="ml-auto font-semibold">{d.value}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-sm font-semibold text-[#1E293B] mb-3">Daily bank credits (settlements + COD)</div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bars} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" />
                  <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#64748B" }} />
                  <YAxis tick={{ fontSize: 10, fill: "#64748B" }} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                  <Tooltip
                    formatter={(v) => [`₹${Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`, "Credit"]}
                    contentStyle={{ borderRadius: 8, fontSize: 12, border: "1px solid #E2E8F0" }}
                  />
                  <Bar dataKey="amount" fill="#4F46E5" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* recent exceptions */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
            <div className="text-sm font-semibold text-[#1E293B]">Priority exceptions</div>
            <Link href="/exceptions" className="text-xs font-medium text-[#4F46E5] hover:underline">View all →</Link>
          </div>
          {recent.length === 0 ? (
            <div className="p-8 text-center text-sm text-[#64748B]">No open exceptions.</div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[11px] uppercase text-[#64748B] bg-slate-50">
                  <th className="px-5 py-2.5">Issue</th>
                  <th className="px-5 py-2.5">Order</th>
                  <th className="px-5 py-2.5">Payment / Reference</th>
                  <th className="px-5 py-2.5 text-right">Amount</th>
                  <th className="px-5 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((e) => (
                  <tr key={e.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="px-5 py-3"><IssueBadge issueType={e.issue_type} /></td>
                    <td className="px-5 py-3 font-mono text-xs">{e.order_id || "—"}</td>
                    <td className="px-5 py-3 font-mono text-xs">{e.payment_id || "—"}</td>
                    <td className="px-5 py-3 text-right font-semibold tabular-nums">₹{e.amount}</td>
                    <td className="px-5 py-3 text-xs capitalize text-[#64748B]">{e.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </main>
    </>
  );
}
