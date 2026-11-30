import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { api, SettingsData } from "../lib/api";

export const SettingsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const [form, setForm] = useState<SettingsData | null>(null);
  const [savedMsg, setSavedMsg] = useState("");

  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const mut = useMutation({
    mutationFn: (payload: SettingsData) =>
      api.updateSettings({
        llm_provider: payload.llm_provider,
        weights: payload.weights,
        freshness_hours: payload.freshness_hours,
        budgets: payload.budgets,
        authority_labels: payload.authority_labels,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setSavedMsg("Settings saved.");
      setTimeout(() => setSavedMsg(""), 2500);
    },
  });

  if (!form) return <div className="text-slate-400">Loading settings...</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-100">Middleware Settings</h1>
          <p className="text-sm text-slate-400 mt-1">
            Configure LLM provider, impact score weights, category freshness targets, and verification budgets.
          </p>
        </div>
        <button
          type="button"
          onClick={() => mut.mutate(form)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-sm font-medium"
        >
          <Save className="w-4 h-4" />
          Save Configuration
        </button>
      </div>

      {savedMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs">
          {savedMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-200">LLM Provider Mode</h2>
          <select
            value={form.llm_provider}
            onChange={(e) =>
              setForm({ ...form, llm_provider: e.target.value as SettingsData["llm_provider"] })
            }
            className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
          >
            <option value="deterministic">Deterministic Local Demo Mode (No API Key Required)</option>
            <option value="gemini">Google Gemini API (Requires GEMINI_API_KEY in .env)</option>
            <option value="openai">OpenAI-Compatible API (Requires OPENAI_API_KEY in .env)</option>
          </select>
          <div className="text-xs text-slate-400 space-y-1">
            <div>Gemini Key Configured: {form.external_keys_configured?.gemini ? "Yes" : "No"}</div>
            <div>OpenAI Key Configured: {form.external_keys_configured?.openai ? "Yes" : "No"}</div>
            <div>External Search Configured: {form.external_keys_configured?.search ? "Yes" : "No (Local Ledger Only)"}</div>
          </div>
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">
            Decision-Impact Heuristic Weights (R = wV·V + wI·I + wA·A + wU·U)
          </h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            {Object.entries(form.weights).map(([k, v]) => (
              <div key={k}>
                <label className="block text-slate-400 mb-1 capitalize">{k.replace("_", " ")}</label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={v}
                  onChange={(e) =>
                    setForm({ ...form, weights: { ...form.weights, [k]: Number(e.target.value) } })
                  }
                  className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-slate-100"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Freshness Targets (Hours)</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            {Object.entries(form.freshness_hours).map(([cat, hrs]) => (
              <div key={cat}>
                <label className="block text-slate-400 mb-1">{cat}</label>
                <input
                  type="number"
                  min="1"
                  value={hrs}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      freshness_hours: { ...form.freshness_hours, [cat]: Number(e.target.value) },
                    })
                  }
                  className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-slate-100"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Low-Token Processing Budgets</h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            {Object.entries(form.budgets).map(([k, val]) => (
              <div key={k}>
                <label className="block text-slate-400 mb-1">{k.replace(/_/g, " ")}</label>
                <input
                  type="number"
                  min="1"
                  value={val}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      budgets: { ...form.budgets, [k]: Number(e.target.value) },
                    })
                  }
                  className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-slate-100"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#0f1623] border border-slate-800/80 rounded-xl p-5 space-y-3 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-200">Source Authority Ranking Labels</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            {Object.entries(form.authority_labels).map(([lvl, label]) => (
              <div key={lvl}>
                <label className="block text-slate-400 mb-1">Authority Level {lvl}</label>
                <input
                  type="text"
                  value={label}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      authority_labels: { ...form.authority_labels, [lvl]: e.target.value },
                    })
                  }
                  className="w-full bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-slate-100"
                />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
