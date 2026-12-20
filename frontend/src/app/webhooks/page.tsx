"use client";
import { useCallback, useEffect, useState } from "react";
import { Header } from "@/components/header";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { RefreshCw } from "lucide-react";

type Event = {
  id: string; event_id: string; event_type: string; gateway: string | null;
  payment_id: string | null; order_id: string | null; refund_id: string | null;
  amount: string; signature_valid: boolean; processing_status: string;
  error_message: string | null; received_at: string; processed_at: string | null;
};

export default function WebhooksPage() {
  const [events, setEvents] = useState<Event[]>([]);
  const [auto, setAuto] = useState(true);

  const load = useCallback(() => {
    api.get<Event[]>("/api/v1/webhooks/events?limit=50").then(setEvents).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    if (!auto) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [load, auto]);

  const verified = events.filter((e) => e.signature_valid).length;

  return (
    <>
      <Header title="Live Webhook Monitor" subtitle="HMAC-SHA256 signed · idempotent · out-of-order safe" />
      <main className="p-8 space-y-5">
        <div className="grid grid-cols-4 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-xs font-medium text-[#64748B] uppercase">Events received</div>
            <div className="text-2xl font-semibold mt-2 tabular-nums">{events.length}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-xs font-medium text-[#64748B] uppercase">Signatures verified</div>
            <div className="text-2xl font-semibold mt-2 text-emerald-600 tabular-nums">{verified}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-xs font-medium text-[#64748B] uppercase">Processed</div>
            <div className="text-2xl font-semibold mt-2 tabular-nums">
              {events.filter((e) => e.processing_status === "processed").length}
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="text-xs font-medium text-[#64748B] uppercase">Failed / rejected</div>
            <div className="text-2xl font-semibold mt-2 text-red-600 tabular-nums">
              {events.filter((e) => e.processing_status === "failed").length}
            </div>
          </div>
        </div>

        <div className="bg-[#0F172A] rounded-xl p-5 text-slate-300 text-xs font-mono space-y-1.5">
          <div className="text-slate-500 font-sans text-[11px] uppercase tracking-wide mb-2">Replay the month&apos;s events against this endpoint</div>
          <div>python3 webhook_emitter.py \</div>
          <div className="pl-4">--url <span className="text-indigo-300">https://your-app.example.com/api/v1/webhooks/payments</span> \</div>
          <div className="pl-4">--secret <span className="text-amber-300">$WEBHOOK_SECRET</span></div>
          <div className="pt-2 text-slate-500 font-sans">
            Every request carries X-Signature = hex(HMAC_SHA256(secret, raw body)) and a unique X-Event-Id.
            Bad signatures → 401 with zero state change. Duplicate event ids → 2xx without reprocessing.
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
            <div className="text-sm font-semibold text-[#1E293B]">Event stream</div>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-1.5 text-xs text-[#64748B] cursor-pointer">
                <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
                auto-refresh
              </label>
              <button onClick={load} className="text-[#4F46E5] hover:text-indigo-700" title="Refresh">
                <RefreshCw size={15} />
              </button>
            </div>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase text-[#64748B] bg-slate-50">
                <th className="px-5 py-2.5">Event ID</th>
                <th className="px-5 py-2.5">Type</th>
                <th className="px-5 py-2.5">Gateway</th>
                <th className="px-5 py-2.5">Order / Payment</th>
                <th className="px-5 py-2.5 text-right">Amount</th>
                <th className="px-5 py-2.5">Signature</th>
                <th className="px-5 py-2.5">Status</th>
                <th className="px-5 py-2.5">Received</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id} className="border-t border-slate-100 hover:bg-slate-50">
                  <td className="px-5 py-3 font-mono text-xs">{e.event_id}</td>
                  <td className="px-5 py-3 text-xs">{e.event_type}</td>
                  <td className="px-5 py-3 text-xs text-[#64748B]">{e.gateway ?? "—"}</td>
                  <td className="px-5 py-3 font-mono text-xs">
                    {e.order_id || "—"} / {e.payment_id || "—"}
                  </td>
                  <td className="px-5 py-3 text-right tabular-nums">₹{e.amount}</td>
                  <td className="px-5 py-3">
                    {e.signature_valid
                      ? <span className="text-emerald-600 text-xs font-semibold">✓ verified</span>
                      : <span className="text-red-600 text-xs font-semibold">✗ rejected</span>}
                  </td>
                  <td className="px-5 py-3"><StatusBadge status={e.processing_status} /></td>
                  <td className="px-5 py-3 text-xs text-[#64748B]">
                    {new Date(e.received_at).toLocaleTimeString("en-IN")}
                  </td>
                </tr>
              ))}
              {events.length === 0 && (
                <tr><td colSpan={8} className="px-5 py-10 text-center text-sm text-[#64748B]">
                  No webhook events yet — run webhook_emitter.py against this endpoint.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </main>
    </>
  );
}
