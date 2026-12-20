"use client";
import { useCallback, useEffect, useState } from "react";
import { Header } from "@/components/header";
import { api, API_BASE } from "@/lib/api";

type Batch = {
  id: string; file_name: string; file_type: string;
  total_rows: number; processed_rows: number; rejected_rows: number;
  status: string; created_at: string;
};

const TYPES = [
  ["orders", "store_orders.csv"],
  ["razorpay_payments", "razorpay_payments.csv"],
  ["cashfree_payments", "cashfree_payments.csv"],
  ["refunds", "refunds.csv"],
  ["chargebacks", "chargebacks.csv"],
  ["razorpay_settlements", "razorpay_settlements.csv"],
  ["cashfree_settlements", "cashfree_settlements.csv"],
  ["cod_remittances", "cod_remittances.csv"],
  ["bank_statement", "bank_statement.csv"],
];

export default function ImportsPage() {
  const [batches, setBatches] = useState<Batch[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    api.get<Batch[]>("/api/v1/imports").then(setBatches).catch(() => setBatches([]));
  }, []);
  useEffect(load, [load]);

  async function seed() {
    setBusy("seed"); setMsg(null);
    try {
      const r = await api.send<{ results: { file_type: string; status: string; rows?: number }[] }>(
        "/api/v1/imports/seed", "POST");
      setMsg(`Imported ${r.results.filter((x) => x.status === "imported").length} files, skipped ${r.results.filter((x) => x.status === "already_imported").length} already present.`);
      load();
    } catch (e) { setMsg(`Seed failed: ${e}`); }
    setBusy(null);
  }

  async function upload(fileType: string, file: File) {
    setBusy(fileType); setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`${API_BASE}/api/v1/imports/${fileType}`, { method: "POST", body: fd });
      const body = await res.json();
      if (!res.ok) throw new Error(JSON.stringify(body));
      setMsg(`${fileType}: ${body.status} (${body.rows ?? 0} rows)`);
      load();
    } catch (e) { setMsg(`Upload failed: ${e}`); }
    setBusy(null);
  }

  return (
    <>
      <Header title="Import Centre" subtitle="Upload challenge CSVs — validated, deduplicated, audited" />
      <main className="p-8 space-y-6">
        {msg && (
          <div className="rounded-lg bg-indigo-50 border border-indigo-200 px-4 py-3 text-sm text-indigo-700">{msg}</div>
        )}

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-sm font-semibold text-[#1E293B]">Challenge data folder</div>
            <div className="text-xs text-[#64748B] mt-1">
              One-click import of all nine supplied files. Re-importing the same file (SHA-256) is a no-op —
              duplicates can never double-count.
            </div>
          </div>
          <button
            onClick={seed}
            disabled={busy !== null}
            className="px-4 py-2.5 bg-[#4F46E5] text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy === "seed" ? "Importing…" : "Import data/ folder"}
          </button>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 text-sm font-semibold text-[#1E293B]">
            Upload a single file
          </div>
          <div className="grid grid-cols-3 gap-4 p-5">
            {TYPES.map(([type, fname]) => (
              <label
                key={type}
                className="border border-dashed border-slate-300 rounded-lg p-4 hover:border-[#4F46E5] hover:bg-indigo-50/40 cursor-pointer transition-colors"
              >
                <div className="text-xs font-semibold text-[#1E293B]">{type}</div>
                <div className="text-[11px] text-[#64748B] mt-0.5">{fname}</div>
                <input
                  type="file"
                  accept=".csv"
                  className="hidden"
                  disabled={busy !== null}
                  onChange={(ev) => {
                    const f = ev.target.files?.[0];
                    if (f) upload(type, f);
                  }}
                />
                <div className="text-[11px] text-[#4F46E5] mt-2 font-medium">
                  {busy === type ? "Uploading…" : "Choose CSV…"}
                </div>
              </label>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 text-sm font-semibold text-[#1E293B]">Import history</div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase text-[#64748B] bg-slate-50">
                <th className="px-5 py-2.5">File</th>
                <th className="px-5 py-2.5">Type</th>
                <th className="px-5 py-2.5 text-right">Rows</th>
                <th className="px-5 py-2.5 text-right">Rejected</th>
                <th className="px-5 py-2.5">Status</th>
                <th className="px-5 py-2.5">Imported</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((b) => (
                <tr key={b.id} className="border-t border-slate-100">
                  <td className="px-5 py-3 font-mono text-xs">{b.file_name}</td>
                  <td className="px-5 py-3 text-xs text-[#64748B]">{b.file_type}</td>
                  <td className="px-5 py-3 text-right tabular-nums">{b.processed_rows}</td>
                  <td className="px-5 py-3 text-right tabular-nums">{b.rejected_rows}</td>
                  <td className="px-5 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      b.status === "completed" ? "bg-emerald-50 text-emerald-600" : "bg-slate-100 text-slate-500"}`}>
                      {b.status}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-xs text-[#64748B]">{new Date(b.created_at).toLocaleString("en-IN")}</td>
                </tr>
              ))}
              {batches.length === 0 && (
                <tr><td colSpan={6} className="px-5 py-8 text-center text-sm text-[#64748B]">No imports yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </main>
    </>
  );
}
