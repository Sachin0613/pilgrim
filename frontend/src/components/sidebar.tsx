"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, Upload, RefreshCw, AlertTriangle, Webhook,
  FileBarChart, Settings,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { section: "Workspace", items: [
    { href: "/", label: "Overview", icon: LayoutDashboard },
    { href: "/imports", label: "Import Data", icon: Upload },
    { href: "/reconciliation", label: "Reconcile", icon: RefreshCw },
    { href: "/exceptions", label: "Exceptions", icon: AlertTriangle },
  ]},
  { section: "Monitoring", items: [
    { href: "/webhooks", label: "Webhooks", icon: Webhook },
  ]},
  { section: "Analytics", items: [
    { href: "/reports", label: "Reports", icon: FileBarChart },
  ]},
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="w-60 shrink-0 bg-[#0F172A] text-slate-300 min-h-screen flex flex-col">
      <div className="px-5 py-5 border-b border-slate-800">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-[#4F46E5] flex items-center justify-center text-white font-bold text-sm">R</div>
          <div>
            <div className="text-white font-semibold leading-tight">ReconcileIQ</div>
            <div className="text-[11px] text-slate-500">Financial Operations</div>
          </div>
        </div>
      </div>
      <nav className="flex-1 py-4 space-y-5">
        {NAV.map((grp) => (
          <div key={grp.section}>
            <div className="px-5 pb-1.5 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
              {grp.section}
            </div>
            {grp.items.map((it) => {
              const active = path === it.href;
              const Icon = it.icon;
              return (
                <Link
                  key={it.href}
                  href={it.href}
                  className={cn(
                    "flex items-center gap-3 px-5 py-2 text-sm transition-colors",
                    active
                      ? "bg-slate-800/70 text-white border-l-2 border-[#4F46E5]"
                      : "hover:bg-slate-800/40 hover:text-white border-l-2 border-transparent"
                  )}
                >
                  <Icon size={16} className={active ? "text-[#818CF8]" : ""} />
                  {it.label}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="px-5 py-4 border-t border-slate-800 text-[11px] text-slate-500 flex items-center gap-2">
        <Settings size={13} /> Rules v1.0 · Nov 2026
      </div>
    </aside>
  );
}
