import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { History, Search } from "lucide-react";
import { api, ClaimItem } from "../lib/api";
import { StatusBadge } from "../components/StatusBadge";

const STATUS_FILTERS = ["", "CURRENT", "SUPERSEDED", "CONFLICTED", "UNVERIFIED", "EXPIRED"];

export const LedgerPage: React.FC = () => {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [selectedClaim, setSelectedClaim] = useState<ClaimItem | null>(null);

  const { data: claims = [], isLoading } = useQuery({
    queryKey: ["claims", status, search],
    queryFn: () => api.getClaims({ status: status || undefined, search: search || undefined }),
  });

  const { data: history = [] } = useQuery({
    queryKey: ["claim-history", selectedClaim?.claim_id],
    queryFn: () => (selectedClaim ? api.getClaimHistory(selectedClaim.claim_id) : Promise.resolve([])),
    enabled: Boolean(selectedClaim),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Temporal Evidence Ledger</h1>
        <p className="text-sm text-slate-400 mt-1">
          Persistent claim-level ledger preserving current, superseded, conflicted, and historical facts.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#0f1623] border border-slate-800/80 rounded-xl p-4">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st || "ALL"}
              type="button"
              onClick={() => setStatus(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                status === st
                  ? "bg-cyan-600/20 text-cyan-300 border-cyan-500/40"
                  : "bg-[#090d16] text-slate-400 border-slate-800 hover:text-slate-200"
              }`}
            >
              {st || "ALL"}
            </button>
          ))}
        </div>
        <div className="relative w-64">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search subject, attribute, value..."
            className="w-full bg-[#090d16] border border-slate-700 rounded-lg pl-9 pr-3 py-1.5 text-xs text-slate-100"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 overflow-x-auto">
          {isLoading ? (
            <div className="text-sm text-slate-400">Loading claims...</div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="pb-2 font-medium">Subject / Attribute</th>
                  <th className="pb-2 font-medium">Value</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Verification</th>
                  <th className="pb-2 font-medium">Source</th>
                  <th className="pb-2 font-medium">Conf</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {claims.map((c) => (
                  <tr
                    key={c.claim_id}
                    onClick={() => setSelectedClaim(c)}
                    className={`cursor-pointer transition-colors ${
                      selectedClaim?.claim_id === c.claim_id ? "bg-cyan-500/10" : "hover:bg-slate-800/40"
                    }`}
                  >
                    <td className="py-2.5">
                      <div className="font-medium text-slate-200">{c.normalized_subject}</div>
                      <div className="text-slate-500">{c.attribute}</div>
                    </td>
                    <td className="py-2.5 font-medium text-cyan-200">{c.value}</td>
                    <td className="py-2.5"><StatusBadge value={c.status} /></td>
                    <td className="py-2.5"><StatusBadge value={c.verification_status} /></td>
                    <td className="py-2.5">
                      <div className="text-slate-300">{c.source_document_id}</div>
                      <div className="text-[11px] text-slate-500">Auth L{c.source_authority}</div>
                    </td>
                    <td className="py-2.5 font-mono">{(c.extraction_confidence * 100).toFixed(0)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <History className="w-4 h-4 text-cyan-400" />
            Claim History & Provenance
          </div>
          {!selectedClaim ? (
            <div className="text-xs text-slate-500">
              Select any claim from the ledger to inspect its original text, provenance, and supersession history.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-lg bg-[#090d16] border border-slate-800 space-y-1">
                <div className="font-mono text-cyan-300">{selectedClaim.claim_id}</div>
                <div className="text-slate-200 font-medium">
                  {selectedClaim.normalized_subject} — {selectedClaim.attribute}: {selectedClaim.value}
                </div>
                <div className="text-slate-400 italic">&ldquo;{selectedClaim.original_text}&rdquo;</div>
                {selectedClaim.uncertainty_reason && (
                  <div className="text-amber-300 mt-1">Uncertainty: {selectedClaim.uncertainty_reason}</div>
                )}
              </div>

              <div className="text-slate-400 font-medium">Change Timeline ({history.length})</div>
              {history.length === 0 ? (
                <div className="text-slate-500">No supersession or conflict events for this claim.</div>
              ) : (
                <div className="space-y-2">
                  {history.map((h) => (
                    <div key={h.history_id} className="p-2.5 rounded-lg bg-[#141d2e] border border-slate-800 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-slate-300 font-medium">{h.attribute}</span>
                        <StatusBadge value={h.verification_status} />
                      </div>
                      <div>
                        <span className="line-through text-rose-400">{h.old_value}</span>
                        <span className="mx-1.5 text-slate-500">→</span>
                        <span className="text-emerald-400">{h.new_value}</span>
                      </div>
                      <div className="text-[11px] text-slate-400">{h.reason}</div>
                      <div className="text-[10px] text-slate-500">
                        {h.previous_source_id} → {h.new_source_id}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
