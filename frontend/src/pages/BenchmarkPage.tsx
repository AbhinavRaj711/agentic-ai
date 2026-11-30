import React from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, BarChart3 } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, Legend } from "recharts";
import { api, BenchmarkReport } from "../lib/api";

const MODE_LABELS: Record<string, string> = {
  ordinary_rag: "Ordinary RAG",
  full_verification: "Full Verification",
  datapulse: "DataPulse 2.0",
};

export const BenchmarkPage: React.FC = () => {
  const mut = useMutation({ mutationFn: api.runBenchmark });
  const report: BenchmarkReport | undefined = mut.data;

  const chartData =
    report?.summary.map((s) => ({
      name: MODE_LABELS[s.mode] || s.mode,
      Accuracy: Math.round(s.answer_accuracy * 100),
      "Stale Rate": Math.round(s.stale_answer_rate * 100),
      "Claims Verified": s.claims_verified,
      "Total Tokens": s.input_tokens + s.output_tokens,
    })) ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Three-Way Benchmark Lab</h1>
          <p className="text-sm text-slate-400 mt-1">
            Live measured comparison of Ordinary RAG vs Full Verification RAG vs DataPulse 2.0.
          </p>
        </div>
        <button
          type="button"
          disabled={mut.isPending}
          onClick={() => mut.mutate()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-sm font-medium"
        >
          <Play className="w-4 h-4" />
          {mut.isPending ? "Running Benchmark..." : "Run 3-Way Benchmark"}
        </button>
      </div>

      {!report && !mut.isPending && (
        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-8 text-center text-sm text-slate-400">
          <BarChart3 className="w-8 h-8 text-cyan-400 mx-auto mb-3" />
          Click &ldquo;Run 3-Way Benchmark&rdquo; to execute the 5-case evaluation suite across all three modes and measure accuracy, stale answer rate, verification volume, tokens, and latency.
        </div>
      )}

      {report && (
        <div className="space-y-6">
          <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 overflow-x-auto">
            <h2 className="text-sm font-semibold text-slate-200 mb-4">
              Measured Comparison Summary ({report.total_cases} Benchmark Cases)
            </h2>
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="pb-2 font-medium">Mode</th>
                  <th className="pb-2 font-medium">Answer Accuracy</th>
                  <th className="pb-2 font-medium">Stale Answer Rate</th>
                  <th className="pb-2 font-medium">Claims Verified</th>
                  <th className="pb-2 font-medium">Input Tokens</th>
                  <th className="pb-2 font-medium">Output Tokens</th>
                  <th className="pb-2 font-medium">API Calls</th>
                  <th className="pb-2 font-medium">Avg Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {report.summary.map((s) => (
                  <tr key={s.mode} className="text-slate-200">
                    <td className="py-3 font-semibold text-cyan-300">{MODE_LABELS[s.mode] || s.mode}</td>
                    <td className="py-3 font-mono">{(s.answer_accuracy * 100).toFixed(1)}%</td>
                    <td className="py-3 font-mono">{(s.stale_answer_rate * 100).toFixed(1)}%</td>
                    <td className="py-3 font-mono">{s.claims_verified}</td>
                    <td className="py-3 font-mono">{s.input_tokens}</td>
                    <td className="py-3 font-mono">{s.output_tokens}</td>
                    <td className="py-3 font-mono">{s.api_calls}</td>
                    <td className="py-3 font-mono">{s.latency_ms.toFixed(2)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-200 mb-3">Accuracy vs Stale Answer Rate (%)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                    <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 100]} />
                    <Tooltip contentStyle={{ backgroundColor: "#0c121e", borderColor: "#1e293b", fontSize: "12px" }} />
                    <Legend />
                    <Bar dataKey="Accuracy" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Stale Rate" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-200 mb-3">Total Token Consumption</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                    <YAxis stroke="#94a3b8" fontSize={12} />
                    <Tooltip contentStyle={{ backgroundColor: "#0c121e", borderColor: "#1e293b", fontSize: "12px" }} />
                    <Legend />
                    <Bar dataKey="Total Tokens" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Claims Verified" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-200">Per-Case Breakdown</h3>
            {report.case_results.map((c) => (
              <div key={c.case_id} className="p-3.5 rounded-lg bg-[#141d2e]/60 border border-slate-800 space-y-2">
                <div className="text-xs font-semibold text-cyan-300">
                  {c.case_id}: <span className="text-slate-100">{c.query}</span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                  {(["ordinary_rag", "full_verification", "datapulse"] as const).map((m) => {
                    const info = c.modes[m];
                    return (
                      <div key={m} className="p-2.5 rounded bg-[#090d16] border border-slate-800 space-y-1">
                        <div className="flex items-center justify-between font-medium">
                          <span className="text-slate-300">{MODE_LABELS[m]}</span>
                          <span className={info.accurate ? "text-emerald-400" : "text-rose-400"}>
                            {info.accurate ? "PASS" : info.stale ? "STALE" : "FAIL"}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 line-clamp-3">{info.answer_preview}</div>
                        <div className="text-[10px] text-slate-500">
                          Verified: {info.claims_verified} • Reused: {info.claims_reused} • Tokens:{" "}
                          {info.input_tokens + info.output_tokens}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
