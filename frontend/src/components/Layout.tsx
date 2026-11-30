import React from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  MessageSquare,
  FileText,
  Database,
  GitCompare,
  ShieldCheck,
  BarChart3,
  Settings,
  Cpu,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: Activity },
  { to: "/ask", label: "Ask DataPulse", icon: MessageSquare },
  { to: "/documents", label: "Document Library", icon: FileText },
  { to: "/ledger", label: "Evidence Ledger", icon: Database },
  { to: "/changes", label: "Change Detection", icon: GitCompare },
  { to: "/verification", label: "Verification Center", icon: ShieldCheck },
  { to: "/benchmark", label: "Benchmark Lab", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return (
    <div className="min-h-screen flex bg-[#090d16] text-slate-100">
      <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-[#0c121e] flex flex-col">
        <div className="px-5 py-5 border-b border-slate-800/80">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
              <Cpu className="w-4 h-4" />
            </div>
            <div>
              <div className="font-semibold tracking-tight text-slate-100 text-base">DataPulse 2.0</div>
              <div className="text-[11px] text-cyan-400/90 font-medium">Evidence & Freshness</div>
            </div>
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-400">
            Don&apos;t refresh everything. Verify what could change the decision.
          </p>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/25"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 border border-transparent"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800/80 text-xs text-slate-500">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            <span className="text-slate-300 font-medium">Middleware Online</span>
          </div>
          <div className="mt-1">SQLite Temporal Ledger</div>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-6">{children}</div>
      </main>
    </div>
  );
};
