import { ISSUE_META } from "@/lib/api";

export function IssueBadge({ issueType }: { issueType: string }) {
  const meta = ISSUE_META[issueType] ?? { label: issueType, color: "#475569", bg: "#F1F5F9" };
  return (
    <span
      className="inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap"
      style={{ color: meta.color, background: meta.bg }}
    >
      {issueType}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { c: string; b: string }> = {
    open: { c: "#DC2626", b: "#FEE2E2" },
    investigating: { c: "#D97706", b: "#FEF3C7" },
    resolved: { c: "#059669", b: "#D1FAE5" },
    closed: { c: "#64748B", b: "#F1F5F9" },
    processed: { c: "#059669", b: "#D1FAE5" },
    failed: { c: "#DC2626", b: "#FEE2E2" },
    duplicate: { c: "#4F46E5", b: "#E0E7FF" },
  };
  const m = map[status] ?? { c: "#64748B", b: "#F1F5F9" };
  return (
    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize"
      style={{ color: m.c, background: m.b }}>
      {status}
    </span>
  );
}
