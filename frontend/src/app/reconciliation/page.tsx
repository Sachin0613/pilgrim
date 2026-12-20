"use client";
import { useCallback, useEffect, useState } from "react";
import { Header } from "@/components/header";
import { MetricCard } from "@/components/metric-card";
import { api, rs, type DashboardSummary } from "@/lib/api";

type Run = {
  id: string; status: string; as_of: string; started_at: string;
  completed_at: string | null; total_exceptions: number; balanced: boolean | null;
};

export default function ReconciliationPage() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    api.get<Run[]>("/api/v1/reconciliation/runs").then(setRuns).catch(() => setRuns([]));
    api.get<DashboardSummary>("/api/v1/dashboard/summary").then(setSummary).catch(() => {});
  }, []);
  useEffect(load, [load]);

  async function run() {
    setBusy(true); setMsg(null);
    try {
      const r = await api.send<{ total_exceptions: number; summary: { balanced: boolean } }>(
        "/api/v1/reconciliation/run", "POST");
      setMsg(`Run complete — ${r.total_exceptions} exceptions, balanced=${r.summary.balanced}`);
      load();
    } catch (e) { setMsg(`Run failed: ${e}`); }
    setBusy(false);
  }

  const s = summary?.summary;

  return (
    <>
      <Header title="Reconciliation" subtitle="Deterministic rule engine · rules v1.0 · as of 9 Dec 2026" />
      <main className="p-8 space-y-6">
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-sm font-semibold text-[#1E293B]">Execute reconciliation</div>
            <div className="text-xs text-[#64748B] mt-1">
              Matches orders → payments → settlements → bank credits, refunds, chargebacks and COD remittances.
              Exceptions are fingerprint-deduplicated across runs.
            </div>
          </div>
          <button
            onClick={run}
            disabled={busy}
            className="px-5 py-2.5 bg-[#4F46E5] text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? "Running…" : "▶ Run reconciliation"}
          </button>
        </div>

        {msg && <div className="rounded-lg bg-indigo-50 border border-indigo-200 px-4 py-3 text-sm text-indigo-700">{msg}</div>}

        {s && (
          <div className="grid grid-cols-4 gap-5">
            <MetricCard label="Expected" value={rs(s.expected_paise)} sub="money that should convert to cash" />
            <MetricCard label="Received" value={rs(s.received_paise)} sub="actual bank credits" tone="success" />
            <MetricCard label="In transit" value={rs(s.in_transit_paise)} sub="COD within 10-day window" tone="warning" />
            <MetricCard
              label="Unexplained"
              value={rs(s.unexplained_paise)}
              sub={s.balanced ? "equation ties out ✓" : "needs investigation"}
              tone={s.balanced ? "success" : "danger"}
            />
          </div>
        )}

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 text-sm font-semibold text-[#1E293B]">Run history</div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase text-[#64748B] bg-slate-50">
                <th className="px-5 py-2.5">Run</th>
                <th className="px-5 py-2.5">As of</th>
                <th className="px-5 py-2.5">Started</th>
                <th className="px-5 py-2.5 text-right">Exceptions</th>
                <th className="px-5 py-2.5">Balanced</th>
                <th className="px-5 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="border-t border-slate-100">
                  <td className="px-5 py-3 font-mono text-xs">{r.id.slice(0, 8)}</td>
                  <td className="px-5 py-3">{r.as_of}</td>
                  <td className="px-5 py-3 text-xs text-[#64748B]">{new Date(r.started_at).toLocaleString("en-IN")}</td>
                  <td className="px-5 py-3 text-right font-semibold tabular-nums">{r.total_exceptions}</td>
                  <td className="px-5 py-3">{r.balanced ? "✓" : r.balanced === false ? "✗" : "—"}</td>
                  <td className="px-5 py-3 text-xs capitalize text-[#64748B]">{r.status}</td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr><td colSpan={6} className="px-5 py-8 text-center text-sm text-[#64748B]">No runs yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </main>
    </>
  );
}
