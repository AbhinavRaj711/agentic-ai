import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Check, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { StatusBadge } from "../components/StatusBadge";

export const VerificationPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: claims = [] } = useQuery({ queryKey: ["claims"], queryFn: () => api.getClaims() });
  const { data: logs = [] } = useQuery({ queryKey: ["verif-logs"], queryFn: api.getVerificationLogs });

  const verifyMut = useMutation({
    mutationFn: (claimId: string) => api.verifyClaim(claimId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["claims"] });
      qc.invalidateQueries({ queryKey: ["verif-logs"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const resolveMut = useMutation({
    mutationFn: ({ id, res }: { id: string; res: "ACCEPT_CURRENT" | "MARK_SUPERSEDED" }) =>
      api.resolveClaim(id, res),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["claims"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const attentionClaims = claims.filter((c) =>
    ["CONFLICTED", "UNVERIFIED", "EXPIRED"].includes(c.status) || c.verification_status === "UNVERIFIED"
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Verification Center</h1>
        <p className="text-sm text-slate-400 mt-1">
          Inspect unverified or conflicted claims, trigger selective verification, and audit cache hits.
        </p>
      </div>

      <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-slate-200 mb-3">
          Claims Requiring Review or Verification ({attentionClaims.length})
        </h2>
        {attentionClaims.length === 0 ? (
          <div className="text-xs text-slate-500">All active claims are verified.</div>
        ) : (
          <div className="space-y-3">
            {attentionClaims.map((c) => (
              <div
                key={c.claim_id}
                className="p-3.5 rounded-lg bg-[#141d2e]/60 border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-cyan-300">{c.claim_id}</span>
                    <span className="text-sm font-medium text-slate-100">
                      {c.normalized_subject} ({c.attribute}): {c.value}
                    </span>
                    <StatusBadge value={c.status} />
                    <StatusBadge value={c.verification_status} />
                  </div>
                  <div className="text-xs text-slate-400">
                    Source: {c.source_document_id} (Authority L{c.source_authority})
                    {c.uncertainty_reason && <span className="ml-2 text-amber-300">• {c.uncertainty_reason}</span>}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => verifyMut.mutate(c.claim_id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 text-blue-300 border border-blue-500/30 text-xs font-medium"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Verify Now
                  </button>
                  {c.status === "CONFLICTED" && (
                    <>
                      <button
                        type="button"
                        onClick={() => resolveMut.mutate({ id: c.claim_id, res: "ACCEPT_CURRENT" })}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/30 text-xs"
                      >
                        <Check className="w-3.5 h-3.5" /> Accept
                      </button>
                      <button
                        type="button"
                        onClick={() => resolveMut.mutate({ id: c.claim_id, res: "MARK_SUPERSEDED" })}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-700/40 hover:bg-slate-700 text-slate-300 border border-slate-600 text-xs"
                      >
                        <XCircle className="w-3.5 h-3.5" /> Supersede
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-slate-200 mb-3">Verification Audit Log ({logs.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="pb-2 font-medium">Claim ID</th>
                <th className="pb-2 font-medium">Policy</th>
                <th className="pb-2 font-medium">Status</th>
                <th className="pb-2 font-medium">Cache</th>
                <th className="pb-2 font-medium">Tokens</th>
                <th className="pb-2 font-medium">Latency</th>
                <th className="pb-2 font-medium">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {logs.map((l) => (
                <tr key={l.log_id} className="text-slate-300">
                  <td className="py-2 font-mono text-cyan-300">{l.claim_id}</td>
                  <td className="py-2"><StatusBadge value={l.policy_decision} /></td>
                  <td className="py-2"><StatusBadge value={l.verification_status} /></td>
                  <td className="py-2">{l.cache_hit ? "HIT" : "MISS"}</td>
                  <td className="py-2">{l.tokens_used}</td>
                  <td className="py-2">{l.latency_ms.toFixed(1)} ms</td>
                  <td className="py-2 text-slate-400">{l.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
