import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "./App";

describe("DataPulse 2.0 Frontend", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          counts: {
            total_documents: 6,
            total_claims: 12,
            current_claims: 6,
            superseded_claims: 4,
            conflicted_claims: 0,
            unverified_claims: 2,
            expired_claims: 0,
          },
          telemetry: {
            total_queries: 3,
            total_input_tokens: 120,
            total_output_tokens: 80,
            total_api_calls: 0,
            estimated_cost_usd: 0,
          },
          institutions: ["School of Computing"],
          recent_changes: [],
          recent_verifications: [],
        }),
      })
    );
  });

  it("renders navigation sidebar with all 8 pages and tagline", async () => {
    render(<App />);
    expect(screen.getByText("DataPulse 2.0")).toBeInTheDocument();
    expect(
      screen.getByText(/Don't refresh everything\. Verify what could change the decision\./i)
    ).toBeInTheDocument();

    const navLabels = [
      "Overview",
      "Ask DataPulse",
      "Document Library",
      "Evidence Ledger",
      "Change Detection",
      "Verification Center",
      "Benchmark Lab",
      "Settings",
    ];
    for (const label of navLabels) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }

    expect(await screen.findByText("System Overview")).toBeInTheDocument();
  });
});
