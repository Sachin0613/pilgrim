"use client";
import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";

export function Header({ title, subtitle }: { title: string; subtitle?: string }) {
  const [ready, setReady] = useState<boolean | null>(null);
  useEffect(() => {
    fetch(`${API_BASE}/api/v1/health`)
      .then((r) => r.ok)
      .then(setReady)
      .catch(() => setReady(false));
  }, []);
  return (
    <header className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-8 sticky top-0 z-10">
      <div>
        <h1 className="text-lg font-semibold text-[#1E293B] leading-tight">{title}</h1>
        {subtitle && <p className="text-xs text-[#64748B]">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-4 text-sm">
        <span className="flex items-center gap-1.5 text-xs text-[#64748B]">
          <span
            className={`w-2 h-2 rounded-full ${ready ? "bg-emerald-500" : ready === false ? "bg-red-500" : "bg-slate-300"}`}
          />
          {ready ? "System Online" : ready === false ? "API Offline" : "Checking…"}
        </span>
        <div className="w-8 h-8 rounded-full bg-[#4F46E5] text-white text-xs flex items-center justify-center font-semibold">
          FI
        </div>
      </div>
    </header>
  );
}
