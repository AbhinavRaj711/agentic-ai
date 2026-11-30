import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Send, ChevronDown, ChevronRight, ShieldAlert, CheckCircle, Clock } from "lucide-react";
import { api, AnswerMode, QueryResponse } from "../lib/api";
import { StatusBadge } from "../components/StatusBadge";

const SAMPLE_QUESTIONS = [
  "When and where is the AI/ML workshop?",
  "Can I still register for the AI/ML workshop? What is the deadline?",
  "What was the original AI/ML workshop date?",
  "What changed between the old and new AI/ML workshop announcements?",
  "When is the End-Semester Machine Learning Exam?",
];

export const AskPage: React.FC = () => {
  const [query, setQuery] = useState("When and where is the AI/ML workshop?");
  const [mode, setMode] = useState<AnswerMode>("datapulse");
  const [institution, setInstitution] = useState<string>("");
  const [verifyUrl, setVerifyUrl] = useState<string>("");
  const [traceOpen, setTraceOpen] = useState(false);

  const { data: overview } = useQuery({ queryKey: ["overview"], queryFn: api.getOverview });

  const mutation = useMutation({
    mutationFn: () =>
      api.runQuery({
        query,
        mode,
        institution: institution || undefined,
        verify_external_url: verifyUrl.trim() || undefined,
      }),
  });

  const result: QueryResponse | undefined = mutation.data;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    mutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Ask DataPulse</h1>
        <p className="text-sm text-slate-400 mt-1">
          Decision-aware evidence retrieval, selective verification, and grounded answer generation.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Question</label>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about dates, venues, deadlines, exams, or revisions..."
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3.5 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-cyan-500"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1.5">Mode</label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as AnswerMode)}
                className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-cyan-500"
              >
                <option value="datapulse">DataPulse</option>
                <option value="full_verification">Full Verification</option>
                <option value="ordinary_rag">Ordinary RAG</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1.5">Institution</label>
              <select
                value={institution}
                onChange={(e) => setInstitution(e.target.value)}
                className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-cyan-500"
              >
                <option value="">All Institutions</option>
                {(overview?.institutions ?? []).map((inst) => (
                  <option key={inst} value={inst}>
                    {inst}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">
            Official Verification URL (Optional)
          </label>
          <input
            type="url"
            value={verifyUrl}
            onChange={(e) => setVerifyUrl(e.target.value)}
            placeholder="https://official-institution.edu/notice (optional live cross-check)"
            className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {SAMPLE_QUESTIONS.map((sq) => (
              <button
                key={sq}
                type="button"
                onClick={() => setQuery(sq)}
                className="text-xs px-2.5 py-1 rounded-md bg-slate-800/70 hover:bg-slate-700/70 text-slate-300 border border-slate-700/60 transition-colors"
              >
                {sq}
              </button>
            ))}
          </div>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-sm font-medium transition-colors"
          >
            <Send className="w-4 h-4" />
            {mutation.isPending ? "Verifying..." : "Submit Query"}
          </button>
        </div>
      </form>

      {mutation.isError && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          Error executing query: {(mutation.error as Error).message}
        </div>
      )}

      {result && (
        <div className="space-y-5">
          <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
              <div className="flex items-center gap-2">
                {result.abstained ? (
                  <ShieldAlert className="w-5 h-5 text-amber-400" />
                ) : (
                  <CheckCircle className="w-5 h-5 text-emerald-400" />
                )}
                <span className="text-sm font-semibold text-slate-200">
                  {result.abstained ? "Abstained — Insufficient Reliable Evidence" : "Verified Response"}
                </span>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                  Intent: {result.intent.intent}
                </span>
              </div>
              <div className="flex items-center gap-4 text-xs text-slate-400">
                <span>Reused: <strong className="text-cyan-300">{result.metrics.claims_reused}</strong></span>
                <span>Verified: <strong className="text-blue-300">{result.metrics.claims_verified}</strong></span>
                <span>Escalated: <strong className="text-rose-300">{result.metrics.claims_escalated}</strong></span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5" /> {result.metrics.latency_ms} ms
                </span>
                <span>Tokens: {result.metrics.input_tokens + result.metrics.output_tokens}</span>
              </div>
            </div>

            <div className="text-sm text-slate-100 whitespace-pre-line leading-relaxed bg-[#090d16] p-4 rounded-lg border border-slate-800">
              {result.answer}
            </div>

            <div className="mt-4">
              <button
                type="button"
                onClick={() => setTraceOpen(!traceOpen)}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-cyan-400 hover:text-cyan-300"
              >
                {traceOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                Operational Reasoning Trace ({result.reasoning_trace.length} steps)
              </button>
              {traceOpen && (
                <ul className="mt-2 space-y-1.5 pl-4 border-l border-slate-800 text-xs text-slate-400">
                  {result.reasoning_trace.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {result.evidence.length > 0 && (
            <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
              <h2 className="text-sm font-semibold text-slate-200 mb-3">Claim-Level Evidence & Policy Decisions</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="pb-2 font-medium">Subject / Attribute</th>
                      <th className="pb-2 font-medium">Value</th>
                      <th className="pb-2 font-medium">Policy</th>
                      <th className="pb-2 font-medium">Impact</th>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">Verification</th>
                      <th className="pb-2 font-medium">Source</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {result.evidence.map((ev) => (
                      <tr key={ev.claim_id} className="text-slate-300">
                        <td className="py-2.5">
                          <div className="font-medium text-slate-200">{ev.subject}</div>
                          <div className="text-slate-500">{ev.attribute}</div>
                        </td>
                        <td className="py-2.5 font-medium text-cyan-200">{ev.value}</td>
                        <td className="py-2.5"><StatusBadge value={ev.policy_decision} /></td>
                        <td className="py-2.5 font-mono">{ev.impact_score.toFixed(2)}</td>
                        <td className="py-2.5"><StatusBadge value={ev.status} /></td>
                        <td className="py-2.5"><StatusBadge value={ev.verification_status} /></td>
                        <td className="py-2.5">
                          <div className="text-slate-300">{ev.source_title}</div>
                          <div className="text-[11px] text-slate-500">
                            Authority L{ev.source_authority} • {ev.cache_hit ? "Cache Hit" : "Fresh Check"}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
