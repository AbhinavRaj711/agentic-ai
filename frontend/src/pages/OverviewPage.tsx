import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  FileText,
  Database,
  CheckCircle2,
  History,
  AlertTriangle,
  HelpCircle,
  Zap,
  Coins,
} from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, Cell } from "recharts";
import { api } from "../lib/api";
import { StatusBadge } from "../components/StatusBadge";

export const OverviewPage: React.FC = () => {
  const { data, isLoading, error } = useQuery({
    queryKey: ["overview"],
    queryFn: api.getOverview,
  });

  if (isLoading) return <div className="text-slate-400">Loading system telemetry...</div>;
  if (error || !data) return <div className="text-rose-400">Failed to load overview.</div>;

  const { counts, telemetry, recent_changes, recent_verifications } = data;

  const kpis = [
    { label: "Total Documents", value: counts.total_documents, icon: FileText, color: "text-cyan-400" },
    { label: "Total Claims", value: counts.total_claims, icon: Database, color: "text-blue-400" },
    { label: "Current Claims", value: counts.current_claims, icon: CheckCircle2, color: "text-emerald-400" },
    { label: "Superseded Claims", value: counts.superseded_claims, icon: History, color: "text-slate-300" },
    { label: "Conflicted Claims", value: counts.conflicted_claims, icon: AlertTriangle, color: "text-rose-400" },
    { label: "Unverified Claims", value: counts.unverified_claims, icon: HelpCircle, color: "text-amber-400" },
    {
      label: "Token Consumption",
      value: (telemetry.total_input_tokens + telemetry.total_output_tokens).toLocaleString(),
      icon: Zap,
      color: "text-cyan-400",
    },
    {
      label: "Verification Cost",
      value: `$${telemetry.estimated_cost_usd.toFixed(4)}`,
      icon: Coins,
      color: "text-emerald-400",
    },
  ];

  const chartData = [
    { name: "Current", count: counts.current_claims, fill: "#10b981" },
    { name: "Superseded", count: counts.superseded_claims, fill: "#64748b" },
    { name: "Conflicted", count: counts.conflicted_claims, fill: "#f43f5e" },
    { name: "Unverified", count: counts.unverified_claims, fill: "#f59e0b" },
    { name: "Expired", count: counts.expired_claims, fill: "#d97706" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">System Overview</h1>
        <p className="text-sm text-slate-400 mt-1">
          Real-time claim ledger health, temporal revisions, and verification telemetry.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map(({ label, value, icon: Icon, color }) => (
          <div
            key={label}
            className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-4 flex items-center justify-between"
          >
            <div>
              <div className="text-xs font-medium text-slate-400">{label}</div>
              <div className="text-2xl font-semibold text-slate-100 mt-1">{value}</div>
            </div>
            <div className={`p-2.5 rounded-lg bg-slate-800/60 ${color}`}>
              <Icon className="w-5 h-5" />
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-slate-200 mb-4">Claim Status Distribution</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} tickLine={false} />
                <YAxis stroke="#94a3b8" fontSize={12} tickLine={false} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0c121e",
                    borderColor: "#1e293b",
                    color: "#f1f5f9",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {chartData.map((entry, idx) => (
                    <Cell key={idx} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-200 mb-4">Recent Document & Claim Changes</h2>
          {recent_changes.length === 0 ? (
            <div className="text-sm text-slate-500">No claim changes recorded yet.</div>
          ) : (
            <div className="space-y-3">
              {recent_changes.map((ch) => (
                <div
                  key={ch.history_id}
                  className="p-3 rounded-lg bg-[#141d2e]/70 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                >
                  <div>
                    <div className="text-sm font-medium text-slate-200">
                      {ch.subject} <span className="text-slate-500">({ch.attribute})</span>
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      <span className="line-through text-rose-400/80">{ch.old_value}</span>
                      <span className="mx-2 text-slate-500">→</span>
                      <span className="text-emerald-400 font-medium">{ch.new_value}</span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-1">{ch.reason}</div>
                  </div>
                  <StatusBadge value={ch.verification_status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-slate-200 mb-4">Recent Verification Activity</h2>
        {recent_verifications.length === 0 ? (
          <div className="text-sm text-slate-500">
            No verification operations logged yet. Run a query in Ask DataPulse or verify a claim in Verification Center.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="pb-2 font-medium">Claim ID</th>
                  <th className="pb-2 font-medium">Policy</th>
                  <th className="pb-2 font-medium">Result</th>
                  <th className="pb-2 font-medium">Cache</th>
                  <th className="pb-2 font-medium">Tokens</th>
                  <th className="pb-2 font-medium">Latency</th>
                  <th className="pb-2 font-medium">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {recent_verifications.map((v) => (
                  <tr key={v.log_id} className="text-slate-300">
                    <td className="py-2.5 font-mono text-cyan-300">{v.claim_id}</td>
                    <td className="py-2.5"><StatusBadge value={v.policy_decision} /></td>
                    <td className="py-2.5"><StatusBadge value={v.verification_status} /></td>
                    <td className="py-2.5">{v.cache_hit ? "HIT" : "MISS"}</td>
                    <td className="py-2.5">{v.tokens_used}</td>
                    <td className="py-2.5">{v.latency_ms.toFixed(1)} ms</td>
                    <td className="py-2.5 text-slate-400 max-w-md truncate">{v.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
