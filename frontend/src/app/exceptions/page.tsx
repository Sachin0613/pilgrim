"use client";
import { useCallback, useEffect, useState } from "react";
import { Header } from "@/components/header";
import { IssueBadge, StatusBadge } from "@/components/status-badge";
import { api, rs, API_BASE, type ExceptionItem, ISSUE_META } from "@/lib/api";
import { X, Search, Download, CheckCircle2, StickyNote } from "lucide-react";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ExceptionItem[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("");
  const [issueType, setIssueType] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<ExceptionItem | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (issueType) params.set("issue_type", issueType);
    if (q) params.set("q", q);
    params.set("limit", "200");
    api.get<{ total: number; items: ExceptionItem[] }>(`/api/v1/exceptions?${params}`)
      .then((r) => { setItems(r.items); setTotal(r.total); })
      .catch(() => {});
  }, [status, issueType, q]);

  useEffect(() => {
    const t = setTimeout(load, q ? 300 : 0);
    return () => clearTimeout(t);
  }, [load, q]);

  async function open(id: string) {
    const e = await api.get<ExceptionItem>(`/api/v1/exceptions/${id}`);
    setSelected(e);
  }

  async function setStatusFor(id: string, s: string) {
    setBusy(true);
    await api.send(`/api/v1/exceptions/${id}`, "PATCH", { status: s });
    setSelected((prev) => (prev ? { ...prev, status: s } : prev));
    load();
    setBusy(false);
  }

  async function addNote() {
    if (!selected || !note.trim()) return;
    setBusy(true);
    await api.send(`/api/v1/exceptions/${selected.id}/notes`, "POST", { note });
    const fresh = await api.get<ExceptionItem>(`/api/v1/exceptions/${selected.id}`);
    setSelected(fresh);
    setNote("");
    setBusy(false);
  }

  const types = Object.keys(ISSUE_META);

  return (
    <>
      <Header title="Exception Centre" subtitle={`${total} matching · click a row to investigate`} />
      <main className="p-8 space-y-5">
        {/* filters */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-56">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search order or payment id…"
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
          </div>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="text-sm border border-slate-200 rounded-lg px-3 py-2 bg-white"
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
          <select
            value={issueType}
            onChange={(e) => setIssueType(e.target.value)}
            className="text-sm border border-slate-200 rounded-lg px-3 py-2 bg-white"
          >
            <option value="">All issue types</option>
            {types.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <a
            href={`${API_BASE}/api/v1/reports/exceptions.csv`}
            className="flex items-center gap-1.5 text-sm font-medium text-[#4F46E5] border border-indigo-200 bg-indigo-50 px-3 py-2 rounded-lg hover:bg-indigo-100"
          >
            <Download size={14} /> exceptions.csv
          </a>
        </div>

        {/* table */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase text-[#64748B] bg-slate-50">
                <th className="px-5 py-3">Issue type</th>
                <th className="px-5 py-3">Order</th>
                <th className="px-5 py-3">Payment / Ref</th>
                <th className="px-5 py-3 text-right">Amount</th>
                <th className="px-5 py-3">Explanation</th>
                <th className="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((e) => (
                <tr
                  key={e.id}
                  onClick={() => open(e.id)}
                  className="border-t border-slate-100 hover:bg-slate-50 cursor-pointer"
                >
                  <td className="px-5 py-3"><IssueBadge issueType={e.issue_type} /></td>
                  <td className="px-5 py-3 font-mono text-xs">{e.order_id || "—"}</td>
                  <td className="px-5 py-3 font-mono text-xs">{e.payment_id || "—"}</td>
                  <td className="px-5 py-3 text-right font-semibold tabular-nums">₹{e.amount}</td>
                  <td className="px-5 py-3 text-xs text-[#64748B] max-w-md truncate" title={e.explanation}>
                    {e.explanation}
                  </td>
                  <td className="px-5 py-3"><StatusBadge status={e.status} /></td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={6} className="px-5 py-10 text-center text-sm text-[#64748B]">
                  No exceptions match these filters.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </main>

      {/* investigation drawer */}
      {selected && (
        <div className="fixed inset-0 z-30 flex justify-end">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setSelected(null)} />
          <div className="relative w-[460px] bg-white h-full shadow-2xl overflow-y-auto">
            <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold text-[#1E293B]">Transaction Investigation</div>
                <div className="text-xs text-[#64748B] mt-0.5">{selected.issue_type}</div>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-600">
                <X size={18} />
              </button>
            </div>

            <div className="p-6 space-y-5">
              <div className="flex items-center gap-2">
                <IssueBadge issueType={selected.issue_type} />
                <StatusBadge status={selected.status} />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-[11px] text-[#64748B]">Order</div>
                  <div className="font-mono text-sm mt-0.5">{selected.order_id || "—"}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-[11px] text-[#64748B]">Payment / Reference</div>
                  <div className="font-mono text-sm mt-0.5 break-all">{selected.payment_id || "—"}</div>
                </div>
              </div>

              <div className="rounded-lg border border-red-100 bg-red-50 p-4">
                <div className="text-[11px] text-red-500 font-semibold uppercase">Amount at stake</div>
                <div className="text-2xl font-semibold text-red-600 tabular-nums mt-1">₹{selected.amount}</div>
              </div>

              <div>
                <div className="text-xs font-semibold text-[#64748B] uppercase mb-1.5">Why flagged</div>
                <p className="text-sm text-[#1E293B] leading-relaxed">{selected.explanation}</p>
              </div>

              <div>
                <div className="text-xs font-semibold text-[#64748B] uppercase mb-1.5">Investigation notes</div>
                <div className="space-y-2">
                  {(selected.notes ?? []).map((n) => (
                    <div key={n.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                      <div className="text-[11px] text-[#64748B] mb-1">
                        {n.author} · {new Date(n.created_at).toLocaleString("en-IN")}
                      </div>
                      {n.note}
                    </div>
                  ))}
                  {(selected.notes ?? []).length === 0 && (
                    <div className="text-xs text-slate-400">No notes yet.</div>
                  )}
                </div>
                <div className="mt-2 flex gap-2">
                  <input
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Add an investigation note…"
                    className="flex-1 text-sm border border-slate-200 rounded-lg px-3 py-2"
                    onKeyDown={(e) => e.key === "Enter" && addNote()}
                  />
                  <button
                    onClick={addNote}
                    disabled={busy || !note.trim()}
                    className="px-3 py-2 text-sm border border-slate-200 rounded-lg hover:bg-slate-50 disabled:opacity-50"
                  >
                    <StickyNote size={14} />
                  </button>
                </div>
              </div>

              <div className="flex gap-2 pt-2">
                {selected.status === "open" && (
                  <button
                    onClick={() => setStatusFor(selected.id, "investigating")}
                    disabled={busy}
                    className="flex-1 px-4 py-2.5 text-sm font-medium border border-slate-200 rounded-lg hover:bg-slate-50"
                  >
                    Start investigating
                  </button>
                )}
                {selected.status !== "resolved" && (
                  <button
                    onClick={() => setStatusFor(selected.id, "resolved")}
                    disabled={busy}
                    className="flex-1 flex items-center justify-center gap-1.5 px-4 py-2.5 text-sm font-medium bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <CheckCircle2 size={15} /> Mark resolved
                  </button>
                )}
              </div>

              <div className="text-[11px] text-slate-400 border-t border-slate-100 pt-3">
                Created {new Date(selected.created_at).toLocaleString("en-IN")}
                {selected.resolved_at && ` · resolved ${new Date(selected.resolved_at).toLocaleString("en-IN")}`}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
