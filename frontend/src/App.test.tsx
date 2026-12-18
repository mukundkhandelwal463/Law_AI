import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./app/App";
import { createQueryClient } from "./lib/queryClient";

describe("BharatLaw AI Phase 0 Shell", () => {
  it("renders landing heading, legal notice, and live backend health status", async () => {
    window.history.pushState({}, "", "/");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              app: "BharatLaw AI",
              version: "0.1.0",
              environment: "test",
              timestamp: "2026-12-17T12:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/system/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              app: "BharatLaw AI",
              version: "0.1.0",
              edition: "online",
              offline_ready_architecture: true,
              llm_mode: "self-hosted (ollama)",
              corpus_counts: {
                constitution_articles: 0,
                legislation_acts: 0,
                judgments: 0,
                books: 0,
              },
              modules: [
                {
                  key: "foundation",
                  name: "Platform Foundation & Adapter Boundaries",
                  phase: 0,
                  status: "active",
                  summary: "API v1 health/readiness.",
                },
              ],
              disclosures: ["Research tool only."],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    expect(
      screen.getByRole("heading", {
        name: /Source-Grounded Indian Legal Research/i,
      })
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/API Online · v0\.1\.0 \(test\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Platform Foundation & Adapter Boundaries")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });

  it("displays an explicit error alert when the backend status request fails", async () => {
    window.history.pushState({}, "", "/");
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network down"));

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Could not load system status/i);
    });
  });

  it("renders degraded dependency details on the System Readiness route", async () => {
    window.history.pushState({}, "", "/status");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/ready")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "degraded",
              checks: {
                database: { status: "ok", backend: "postgresql", detail: "Connected" },
                redis: { status: "unavailable", backend: "redis", detail: "Down" },
              },
              timestamp: "2026-12-17T12:00:00Z",
            }),
            { status: 503, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/system/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              app: "BharatLaw AI",
              version: "0.1.0",
              edition: "online",
              offline_ready_architecture: true,
              llm_mode: "self-hosted (ollama)",
              corpus_counts: {
                constitution_articles: 0,
                legislation_acts: 0,
                judgments: 0,
                books: 0,
              },
              modules: [],
              disclosures: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText(/degraded/i)).toBeInTheDocument();
      expect(screen.getByText(/unavailable/i)).toBeInTheDocument();
    });
  });
});
