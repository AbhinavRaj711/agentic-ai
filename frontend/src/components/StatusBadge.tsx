import React from "react";

const STYLES: Record<string, string> = {
  CURRENT: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  VERIFIED_CURRENT: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  REUSE: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  VERIFY: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  SUPERSEDED: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  HISTORICAL: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  VERIFIED_HISTORICAL: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  UNVERIFIED: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  EXPIRED: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  CONFLICTED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  ESCALATE: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  ABSTAIN: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  SOURCE_UNAVAILABLE: "bg-rose-500/15 text-rose-300 border-rose-500/30",
};

export const StatusBadge: React.FC<{ value: string }> = ({ value }) => {
  const cls = STYLES[value] ?? "bg-slate-700/40 text-slate-300 border-slate-600";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${cls}`}>
      {value}
    </span>
  );
};
