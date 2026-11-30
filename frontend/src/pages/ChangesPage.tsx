import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitCompare } from "lucide-react";
import { api } from "../lib/api";
import { StatusBadge } from "../components/StatusBadge";

export const ChangesPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: docs = [] } = useQuery({ queryKey: ["documents"], queryFn: () => api.getDocuments() });
  const { data: diffs = [], isLoading } = useQuery({ queryKey: ["diffs"], queryFn: api.getDiffs });

  const [oldId, setOldId] = useState("");
  const [newId, setNewId] = useState("");

  const compareMut = useMutation({
    mutationFn: () => api.compareDocuments(oldId, newId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["diffs"] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Change Detection & Version Diff</h1>
        <p className="text-sm text-slate-400 mt-1">
          Compare document versions at exact text, normalized text, and claim/attribute levels.
        </p>
      </div>

      <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 flex flex-wrap items-end gap-4">
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs text-slate-400 mb-1">Base / Older Document</label>
          <select
            value={oldId}
            onChange={(e) => setOldId(e.target.value)}
            className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
          >
            <option value="">Select old document...</option>
            {docs.map((d) => (
              <option key={d.document_id} value={d.document_id}>
                {d.document_id} — {d.title}
              </option>
            ))}
          </select>
        </div>
        <div className="flex-1 min-w-[200px]">
          <label className="block text-xs text-slate-400 mb-1">Revised / Newer Document</label>
          <select
            value={newId}
            onChange={(e) => setNewId(e.target.value)}
            className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
          >
            <option value="">Select new document...</option>
            {docs.map((d) => (
              <option key={d.document_id} value={d.document_id}>
                {d.document_id} — {d.title}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          disabled={!oldId || !newId || oldId === newId || compareMut.isPending}
          onClick={() => compareMut.mutate()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-sm font-medium"
        >
          <GitCompare className="w-4 h-4" />
          Compare Versions
        </button>
      </div>

      {isLoading ? (
        <div className="text-sm text-slate-400">Loading diffs...</div>
      ) : (
        <div className="space-y-5">
          {diffs.map((df) => (
            <div key={df.diff_id} className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-slate-100">
                    {df.old_title || df.old_document_id} → {df.new_title || df.new_document_id}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">{df.summary}</div>
                </div>
                <span className="text-xs font-mono px-2.5 py-1 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                  Similarity: {(df.normalized_similarity * 100).toFixed(1)}%
                </span>
              </div>

              {df.changed_claims.length > 0 && (
                <div>
                  <div className="text-xs font-semibold text-slate-300 mb-2">Changed Claims</div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {df.changed_claims.map((c, idx) => (
                      <div key={idx} className="p-3 rounded-lg bg-[#141d2e] border border-slate-800 flex items-center justify-between text-xs">
                        <div>
                          <div className="font-medium text-slate-200">{c.subject} ({c.attribute})</div>
                          <div className="mt-1">
                            <span className="line-through text-rose-400">{c.old_value}</span>
                            <span className="mx-2 text-slate-500">→</span>
                            <span className="text-emerald-400 font-medium">{c.new_value}</span>
                          </div>
                        </div>
                        <StatusBadge value={c.resolution} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                {df.added_claims.length > 0 && (
                  <div className="p-3 rounded-lg bg-emerald-500/5 border border-emerald-500/20">
                    <div className="font-semibold text-emerald-300 mb-1.5">Added Claims ({df.added_claims.length})</div>
                    {df.added_claims.map((a, i) => (
                      <div key={i} className="text-slate-300">+ {a.subject} {a.attribute}: {a.value}</div>
                    ))}
                  </div>
                )}
                {df.removed_claims.length > 0 && (
                  <div className="p-3 rounded-lg bg-rose-500/5 border border-rose-500/20">
                    <div className="font-semibold text-rose-300 mb-1.5">Removed Claims ({df.removed_claims.length})</div>
                    {df.removed_claims.map((r, i) => (
                      <div key={i} className="text-slate-300">- {r.subject} {r.attribute}: {r.value}</div>
                    ))}
                  </div>
                )}
              </div>

              {df.conflicts.length > 0 && (
                <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 space-y-1.5 text-xs">
                  <div className="font-semibold text-rose-300">
                    Possible Contradictions / Authority Conflicts ({df.conflicts.length})
                  </div>
                  {df.conflicts.map((cf, i) => (
                    <div key={i} className="text-slate-200">
                      <span className="font-medium">{cf.subject} ({cf.attribute}):</span>{" "}
                      <span className="text-rose-300">{cf.old_value}</span> vs{" "}
                      <span className="text-amber-300">{cf.new_value}</span> —{" "}
                      <span className="text-slate-400">{cf.reason}</span>
                    </div>
                  ))}
                </div>
              )}

              <div>
                <div className="text-xs font-semibold text-slate-400 mb-1.5">Exact Unified Text Diff</div>
                <pre className="text-[11px] font-mono bg-[#090d16] p-3 rounded-lg border border-slate-800 overflow-x-auto leading-relaxed">
                  {df.exact_diff_lines.length === 0
                    ? "No line-level differences."
                    : df.exact_diff_lines.map((line, i) => {
                        const cls = line.startsWith("+")
                          ? "text-emerald-400"
                          : line.startsWith("-")
                          ? "text-rose-400"
                          : line.startsWith("@@")
                          ? "text-cyan-400"
                          : "text-slate-400";
                        return (
                          <div key={i} className={cls}>
                            {line}
                          </div>
                        );
                      })}
                </pre>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
