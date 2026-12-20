import { cn } from "@/lib/utils";

export function MetricCard({
  label, value, sub, tone = "default", hint,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "default" | "success" | "warning" | "danger" | "primary";
  hint?: string;
}) {
  const tones = {
    default: "text-[#1E293B]",
    success: "text-emerald-600",
    warning: "text-amber-600",
    danger: "text-red-600",
    primary: "text-[#4F46E5]",
  };
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm" title={hint}>
      <div className="text-xs font-medium text-[#64748B] uppercase tracking-wide">{label}</div>
      <div className={cn("text-2xl font-semibold mt-2 tabular-nums", tones[tone])}>{value}</div>
      {sub && <div className="text-xs text-[#64748B] mt-1">{sub}</div>}
    </div>
  );
}
