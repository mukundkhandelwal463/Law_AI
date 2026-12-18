import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./app/App";
import { createQueryClient } from "./lib/queryClient";

describe("BharatLaw AI Phase 0 & Phase 1 UI", () => {
  it("renders landing heading, legal notice, and live backend health status", async () => {
    window.history.pushState({}, "", "/");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ code: "unauthenticated", message: "Auth required", request_id: "1" }),
            { status: 401, headers: { "Content-Type": "application/json" } }
          )
        );
      }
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
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ code: "unauthenticated", message: "Auth required", request_id: "1" }),
            { status: 401, headers: { "Content-Type": "application/json" } }
          )
        );
      }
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

  it("blocks normal user from Admin Control Centre and renders 403 notice", async () => {
    window.history.pushState({}, "", "/admin");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "citizen@example.com",
                full_name: "Citizen User",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T10:00:00Z",
              },
              csrf_token: "csrf-123",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/403 — Access Denied/i);
    });
  });

  it("submits signup form with mandatory online notice and renders server confirmation", async () => {
    window.history.pushState({}, "", "/signup");
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ code: "unauthenticated", message: "Auth required", request_id: "1" }),
            { status: 401, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/auth/signup") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "22222222-2222-2222-2222-222222222222",
                email: "student@example.com",
                full_name: "Law Student",
                role: "user",
                status: "pending_verification",
                mfa_enabled: false,
                email_verified_at: null,
                created_at: "2026-12-18T10:00:00Z",
              },
              email_verification_sent: true,
              delivery_mode: "dev_outbox",
              message: "Account created. Complete email verification before signing in.",
            }),
            { status: 201, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    fireEvent.change(screen.getByLabelText(/Full Name/i), {
      target: { value: "Law Student" },
    });
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "student@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "StrongStudentPass123" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Complete email verification/i);
    });
  });
});
