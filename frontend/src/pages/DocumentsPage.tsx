import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload, FilePlus2, Trash2 } from "lucide-react";
import { api } from "../lib/api";

const CATEGORIES = [
  "Event announcements",
  "Registration notices",
  "Examination schedules",
  "Placement notices",
  "Assignment deadlines",
  "College policies",
  "General announcements",
];

export const DocumentsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: docs = [], isLoading } = useQuery({ queryKey: ["documents"], queryFn: () => api.getDocuments() });

  const [mode, setMode] = useState<"text" | "file">("text");
  const [title, setTitle] = useState("");
  const [institution, setInstitution] = useState("School of Computing");
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [sourceName, setSourceName] = useState("Official Notice");
  const [sourceType, setSourceType] = useState<"official" | "trusted" | "unverified">("official");
  const [authorityLevel, setAuthorityLevel] = useState(1);
  const [supersedesId, setSupersedesId] = useState("");
  const [publishedAt, setPublishedAt] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const createTextMut = useMutation({
    mutationFn: () =>
      api.createTextDocument({
        title,
        institution,
        category,
        source_name: sourceName,
        source_type: sourceType,
        authority_level: authorityLevel,
        source_url: sourceUrl || null,
        published_at: publishedAt ? new Date(publishedAt).toISOString() : null,
        valid_from: validFrom ? new Date(validFrom).toISOString() : null,
        valid_until: validUntil ? new Date(validUntil).toISOString() : null,
        supersedes_document_id: supersedesId || null,
        text,
      }),
    onSuccess: () => {
      setTitle("");
      setText("");
      setSupersedesId("");
      setPublishedAt("");
      setValidFrom("");
      setValidUntil("");
      setSourceUrl("");
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["claims"] });
      qc.invalidateQueries({ queryKey: ["diffs"] });
    },
  });

  const uploadFileMut = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      if (!file) throw new Error("No file selected");
      fd.append("file", file);
      fd.append("title", title || file.name);
      fd.append("institution", institution);
      fd.append("category", category);
      fd.append("source_name", sourceName);
      fd.append("source_type", sourceType);
      fd.append("authority_level", String(authorityLevel));
      if (sourceUrl) fd.append("source_url", sourceUrl);
      if (publishedAt) fd.append("published_at", publishedAt);
      if (validFrom) fd.append("valid_from", validFrom);
      if (validUntil) fd.append("valid_until", validUntil);
      if (supersedesId) fd.append("supersedes_document_id", supersedesId);
      return api.uploadDocumentFile(fd);
    },
    onSuccess: () => {
      setTitle("");
      setFile(null);
      setSupersedesId("");
      setPublishedAt("");
      setValidFrom("");
      setValidUntil("");
      setSourceUrl("");
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["claims"] });
      qc.invalidateQueries({ queryKey: ["diffs"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteDocument(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["claims"] });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "text") {
      if (!title.trim() || !text.trim()) return;
      createTextMut.mutate();
    } else {
      if (!file) return;
      uploadFileMut.mutate();
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Document Library</h1>
        <p className="text-sm text-slate-400 mt-1">
          Ingest PDF, DOCX, TXT, or manual announcements. Upload revised versions to trigger delta claim extraction.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <FilePlus2 className="w-4 h-4 text-cyan-400" /> Ingest New Document or Revision
          </h2>
          <div className="flex rounded-lg bg-[#090d16] p-1 border border-slate-800 text-xs">
            <button
              type="button"
              onClick={() => setMode("text")}
              className={`px-3 py-1 rounded-md ${mode === "text" ? "bg-cyan-600 text-white" : "text-slate-400"}`}
            >
              Paste Text
            </button>
            <button
              type="button"
              onClick={() => setMode("file")}
              className={`px-3 py-1 rounded-md ${mode === "file" ? "bg-cyan-600 text-white" : "text-slate-400"}`}
            >
              Upload PDF / DOCX / TXT
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Document Title</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Revised AI/ML Workshop Notice"
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Institution / Department</label>
            <input
              type="text"
              value={institution}
              onChange={(e) => setInstitution(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Source Name</label>
            <input
              type="text"
              value={sourceName}
              onChange={(e) => setSourceName(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Source Trust</label>
            <select
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value as "official" | "trusted" | "unverified")}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              <option value="official">Official</option>
              <option value="trusted">Trusted Secondary</option>
              <option value="unverified">Unverified</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Authority Level (1=Highest)</label>
            <select
              value={authorityLevel}
              onChange={(e) => setAuthorityLevel(Number(e.target.value))}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              <option value={1}>Level 1 — Official Notice</option>
              <option value={2}>Level 2 — Department</option>
              <option value={3}>Level 3 — Secondary</option>
              <option value={4}>Level 4 — Unverified</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Supersedes Document (Optional)</label>
            <select
              value={supersedesId}
              onChange={(e) => setSupersedesId(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              <option value="">None (New Document)</option>
              {docs.map((d) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.document_id} — {d.title}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Published Date (Optional)</label>
            <input
              type="date"
              value={publishedAt}
              onChange={(e) => setPublishedAt(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Valid From (Optional)</label>
            <input
              type="date"
              value={validFrom}
              onChange={(e) => setValidFrom(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Valid Until (Optional)</label>
            <input
              type="date"
              value={validUntil}
              onChange={(e) => setValidUntil(e.target.value)}
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Official Source URL (Optional)</label>
            <input
              type="url"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder="https://..."
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            />
          </div>
        </div>

        {mode === "text" ? (
          <div>
            <label className="block text-xs text-slate-400 mb-1">Announcement Text</label>
            <textarea
              rows={4}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Published on November 28, 2026.&#10;Workshop date: December 9, 2026&#10;Venue: Main Auditorium"
              className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100 font-mono"
            />
          </div>
        ) : (
          <div>
            <label className="block text-xs text-slate-400 mb-1">Select File (.pdf, .docx, .txt)</label>
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-cyan-600/20 file:text-cyan-300 hover:file:bg-cyan-600/30"
            />
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={createTextMut.isPending || uploadFileMut.isPending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-sm font-medium"
          >
            <Upload className="w-4 h-4" />
            {createTextMut.isPending || uploadFileMut.isPending ? "Processing..." : "Ingest & Extract Claims"}
          </button>
        </div>
      </form>

      <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-slate-200 mb-4">Stored Institutional Documents ({docs.length})</h2>
        {isLoading ? (
          <div className="text-sm text-slate-400">Loading documents...</div>
        ) : (
          <div className="space-y-3">
            {docs.map((d) => (
              <div
                key={d.document_id}
                className="p-4 rounded-lg bg-[#141d2e]/60 border border-slate-800 flex flex-col md:flex-row md:items-start justify-between gap-4"
              >
                <div className="space-y-1 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-cyan-300">{d.document_id}</span>
                    <span className="text-sm font-semibold text-slate-100">{d.title}</span>
                    <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                      v{d.document_version}
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                      Authority L{d.authority_level} ({d.source_type})
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                      {d.processing_status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400">
                    {d.institution} • {d.category} • Published:{" "}
                    {d.published_at_known && d.published_at
                      ? new Date(d.published_at).toLocaleDateString()
                      : "Unknown (not faked)"}
                    {d.supersedes_document_id && (
                      <span className="ml-2 text-amber-300">Supersedes {d.supersedes_document_id}</span>
                    )}
                  </div>
                  <p className="text-xs text-slate-300 bg-[#090d16] p-2.5 rounded border border-slate-800/80 mt-2 whitespace-pre-line">
                    {d.extracted_text}
                  </p>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span className="text-xs text-slate-400">{d.claim_count} claims</span>
                  <button
                    type="button"
                    onClick={() => deleteMut.mutate(d.document_id)}
                    className="p-2 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                    title="Delete document"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
