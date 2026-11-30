export type AnswerMode = "datapulse" | "ordinary_rag" | "full_verification";

export interface OverviewData {
  counts: {
    total_documents: number;
    total_claims: number;
    current_claims: number;
    superseded_claims: number;
    conflicted_claims: number;
    unverified_claims: number;
    expired_claims: number;
  };
  telemetry: {
    total_queries: number;
    total_input_tokens: number;
    total_output_tokens: number;
    total_api_calls: number;
    estimated_cost_usd: number;
  };
  institutions: string[];
  recent_changes: ClaimHistoryItem[];
  recent_verifications: VerificationLogItem[];
}

export interface DocumentItem {
  document_id: string;
  title: string;
  institution: string;
  category: string;
  source_name: string;
  source_type: string;
  authority_level: number;
  source_url?: string | null;
  uploaded_at: string;
  discovered_at: string;
  published_at?: string | null;
  published_at_known: boolean;
  valid_from?: string | null;
  valid_until?: string | null;
  document_version: number;
  content_hash: string;
  extracted_text: string;
  page_count: number;
  processing_status: string;
  supersedes_document_id?: string | null;
  claim_count: number;
}

export interface ClaimItem {
  claim_id: string;
  claim_type: string;
  normalized_subject: string;
  attribute: string;
  value: string;
  normalized_value: string;
  unit?: string | null;
  original_text: string;
  source_document_id: string;
  source_title?: string | null;
  institution?: string | null;
  category?: string | null;
  page_number?: number | null;
  source_authority: number;
  extraction_confidence: number;
  observed_at: string;
  published_at?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  last_verified_at?: string | null;
  status: string;
  supersedes_claim_id?: string | null;
  verification_status: string;
  uncertainty_reason?: string | null;
}

export interface ClaimHistoryItem {
  history_id: string;
  claim_id: string;
  previous_claim_id?: string | null;
  subject: string;
  attribute: string;
  old_value?: string | null;
  new_value?: string | null;
  previous_source_id?: string | null;
  new_source_id?: string | null;
  changed_at: string;
  reason: string;
  verification_status: string;
}

export interface ClaimEvidenceItem {
  claim_id: string;
  subject: string;
  attribute: string;
  value: string;
  status: string;
  verification_status: string;
  policy_decision: "REUSE" | "VERIFY" | "ESCALATE" | "ABSTAIN";
  impact_score: number;
  source_document_id: string;
  source_title: string;
  source_authority: number;
  published_at?: string | null;
  last_verified_at?: string | null;
  confidence: number;
  cache_hit: boolean;
  reason: string;
}

export interface QueryResponse {
  query_id: string;
  query: string;
  mode: AnswerMode;
  intent: {
    intent: string;
    entities: string[];
    required_attributes: string[];
    decision_context: string;
    requires_current_evidence: boolean;
  };
  answer: string;
  abstained: boolean;
  evidence: ClaimEvidenceItem[];
  historical_changes: ClaimHistoryItem[];
  reasoning_trace: string[];
  metrics: {
    claims_reused: number;
    claims_verified: number;
    claims_escalated: number;
    input_tokens: number;
    output_tokens: number;
    api_calls: number;
    latency_ms: number;
  };
}

export interface DocumentDiffItem {
  diff_id: string;
  old_document_id: string;
  new_document_id: string;
  old_title?: string | null;
  new_title?: string | null;
  created_at: string;
  exact_diff_lines: string[];
  normalized_similarity: number;
  changed_claims: Array<{
    subject: string;
    attribute: string;
    old_value: string;
    new_value: string;
    resolution: string;
  }>;
  added_claims: Array<{ subject: string; attribute: string; value: string }>;
  removed_claims: Array<{ subject: string; attribute: string; value: string }>;
  conflicts: Array<{ subject: string; attribute: string; old_value: string; new_value: string; reason: string }>;
  summary: string;
}

export interface VerificationLogItem {
  log_id: string;
  claim_id: string;
  query_text?: string | null;
  policy_decision: string;
  verification_status: string;
  source_inspected?: string | null;
  source_authority?: number | null;
  cache_hit: boolean;
  tokens_used: number;
  latency_ms: number;
  notes: string;
  created_at: string;
}

export interface BenchmarkReport {
  run_at: string;
  total_cases: number;
  summary: Array<{
    mode: AnswerMode;
    answer_accuracy: number;
    stale_answer_rate: number;
    claims_verified: number;
    input_tokens: number;
    output_tokens: number;
    api_calls: number;
    latency_ms: number;
  }>;
  case_results: Array<{
    case_id: string;
    query: string;
    modes: Record<
      AnswerMode,
      {
        accurate: boolean;
        stale: boolean;
        claims_verified: number;
        claims_reused: number;
        input_tokens: number;
        output_tokens: number;
        latency_ms: number;
        answer_preview: string;
      }
    >;
  }>;
}

export interface SettingsData {
  llm_provider: "deterministic" | "gemini" | "openai";
  weights: Record<string, number>;
  freshness_hours: Record<string, number>;
  budgets: Record<string, number>;
  authority_labels: Record<string, string>;
  external_keys_configured?: {
    gemini: boolean;
    openai: boolean;
    search: boolean;
  };
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getOverview: () => req<OverviewData>("/api/overview"),
  getDocuments: (institution?: string) =>
    req<DocumentItem[]>(`/api/documents${institution ? `?institution=${encodeURIComponent(institution)}` : ""}`),
  createTextDocument: (payload: Record<string, unknown>) =>
    req<DocumentItem>("/api/documents/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  uploadDocumentFile: (formData: FormData) =>
    req<DocumentItem>("/api/documents/upload", {
      method: "POST",
      body: formData,
    }),
  deleteDocument: (documentId: string) =>
    req<{ deleted: string }>(`/api/documents/${documentId}`, { method: "DELETE" }),
  getClaims: (params?: { status?: string; institution?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.institution) qs.set("institution", params.institution);
    if (params?.search) qs.set("search", params.search);
    const s = qs.toString();
    return req<ClaimItem[]>(`/api/claims${s ? `?${s}` : ""}`);
  },
  getClaimHistory: (claimId: string) => req<ClaimHistoryItem[]>(`/api/claims/${claimId}/history`),
  verifyClaim: (claimId: string) => req<Record<string, unknown>>(`/api/claims/${claimId}/verify`, { method: "POST" }),
  resolveClaim: (claimId: string, resolution: "ACCEPT_CURRENT" | "MARK_SUPERSEDED") =>
    req<Record<string, unknown>>(`/api/claims/${claimId}/resolve?resolution=${resolution}`, { method: "POST" }),
  getDiffs: () => req<DocumentDiffItem[]>("/api/diffs"),
  compareDocuments: (oldId: string, newId: string) =>
    req<DocumentDiffItem>("/api/diffs/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ old_document_id: oldId, new_document_id: newId }),
    }),
  runQuery: (payload: { query: string; institution?: string; mode: AnswerMode; verify_external_url?: string }) =>
    req<QueryResponse>("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getVerificationLogs: () => req<VerificationLogItem[]>("/api/verifications/logs"),
  runBenchmark: () =>
    req<BenchmarkReport>("/api/benchmark/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    }),
  getSettings: () => req<SettingsData>("/api/settings"),
  updateSettings: (payload: Omit<SettingsData, "external_keys_configured">) =>
    req<{ status: string }>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
