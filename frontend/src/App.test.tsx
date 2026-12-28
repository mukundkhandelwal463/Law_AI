import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./app/App";
import { createQueryClient } from "./lib/queryClient";

describe("BharatLaw AI Phase 0 & Phase 1 UI", () => {
  it("redirects / to unified /assistant workspace and shows clean minimal navigation", async () => {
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
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /Sign in to start private legal research/i })
      ).toBeInTheDocument();
    });
    expect(screen.getAllByRole("link", { name: "New chat" }).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("link", { name: "Search" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Library" }).length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole("link", { name: "Home" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Case Workflow" })).not.toBeInTheDocument();
  });

  it("displays an explicit error alert when the backend readiness request fails on /status", async () => {
    window.history.pushState({}, "", "/status");
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network down"));

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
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

  it("renders approved corpus records with primary and secondary labels in Corpus Library", async () => {
    window.history.pushState({}, "", "/library");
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
      if (url.includes("/legal/documents")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "33333333-3333-3333-3333-333333333333",
                  source_id: "44444444-4444-4444-4444-444444444444",
                  doc_type: "constitution",
                  authority_level: "primary",
                  title: "Constitution Article 21",
                  language: "en",
                  original_filename: "art21.pdf",
                  mime_type: "application/pdf",
                  file_size_bytes: 1200,
                  sha256: "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
                  source_url: "https://legislative.gov.in/",
                  retrieved_at: "2026-12-18T12:00:00Z",
                  status: "published",
                  version: 1,
                  supersedes_document_id: null,
                  page_count: 1,
                  ocr_used: false,
                  ocr_confidence: null,
                  extraction_warnings: [],
                  published_at: "2026-12-18T12:05:00Z",
                  created_at: "2026-12-18T12:00:00Z",
                  updated_at: "2026-12-18T12:05:00Z",
                },
                {
                  id: "55555555-5555-5555-5555-555555555555",
                  source_id: "66666666-6666-6666-6666-666666666666",
                  doc_type: "book",
                  authority_level: "secondary",
                  title: "Licensed Constitutional Commentary",
                  language: "en",
                  original_filename: "book.txt",
                  mime_type: "text/plain",
                  file_size_bytes: 800,
                  sha256: "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
                  source_url: null,
                  retrieved_at: "2026-12-18T12:00:00Z",
                  status: "approved",
                  version: 1,
                  supersedes_document_id: null,
                  page_count: 1,
                  ocr_used: false,
                  ocr_confidence: null,
                  extraction_warnings: [],
                  published_at: null,
                  created_at: "2026-12-18T12:00:00Z",
                  updated_at: "2026-12-18T12:05:00Z",
                },
              ],
              total: 2,
              page: 1,
              page_size: 20,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText("Constitution Article 21")).toBeInTheDocument();
      expect(screen.getByText("Primary Law")).toBeInTheDocument();
      expect(screen.getByText("Secondary")).toBeInTheDocument();
    });
  });

  it("blocks normal user from Admin Ingestion page with 403 notice", async () => {
    window.history.pushState({}, "", "/admin/ingestion");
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

  it("renders Constitution Article 21 verbatim text in Constitution Explorer", async () => {
    window.history.pushState({}, "", "/constitution");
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
      if (url.endsWith("/constitution")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              act: {
                id: "77777777-7777-7777-7777-777777777777",
                document_id: null,
                short_title: "Constitution of India",
                act_number: "Constitution",
                year: 1950,
                kind: "constitution",
                jurisdiction: "central",
                state: null,
                enactment_date: null,
                assent_date: null,
                publication_date: null,
                commencement_date: "1950-01-26",
                repeal_date: null,
                official_source_url: "https://legislative.gov.in/constitution-of-india/",
                status: "published",
              },
              as_of_date: null,
              provisions: [
                {
                  id: "88888888-8888-8888-8888-888888888888",
                  act_id: "77777777-7777-7777-7777-777777777777",
                  kind: "article",
                  number: "21",
                  heading: "Protection of life and personal liberty",
                  parent_id: null,
                  sort_order: 1,
                  historical_status: "current_unfiltered",
                  date_warning: null,
                  resolved_version: {
                    id: "99999999-9999-9999-9999-999999999999",
                    provision_id: "88888888-8888-8888-8888-888888888888",
                    version_number: 1,
                    text: "No person shall be deprived of his life or personal liberty except according to procedure established by law.",
                    effective_from: "1950-01-26",
                    effective_to: null,
                    amended_by_document_id: null,
                    change_note: "Original enactment",
                    status: "published",
                    penalty_metadata: null,
                  },
                },
              ],
              amendments: [],
              notifications: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.includes("/constitution/21")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              act: {
                id: "77777777-7777-7777-7777-777777777777",
                document_id: null,
                short_title: "Constitution of India",
                act_number: "Constitution",
                year: 1950,
                kind: "constitution",
                jurisdiction: "central",
                state: null,
                enactment_date: null,
                assent_date: null,
                publication_date: null,
                commencement_date: "1950-01-26",
                repeal_date: null,
                official_source_url: "https://legislative.gov.in/constitution-of-india/",
                status: "published",
              },
              as_of_date: null,
              article: {
                id: "88888888-8888-8888-8888-888888888888",
                act_id: "77777777-7777-7777-7777-777777777777",
                kind: "article",
                number: "21",
                heading: "Protection of life and personal liberty",
                parent_id: null,
                sort_order: 1,
                historical_status: "current_unfiltered",
                date_warning: null,
                resolved_version: {
                  id: "99999999-9999-9999-9999-999999999999",
                  provision_id: "88888888-8888-8888-8888-888888888888",
                  version_number: 1,
                  text: "No person shall be deprived of his life or personal liberty except according to procedure established by law.",
                  effective_from: "1950-01-26",
                  effective_to: null,
                  amended_by_document_id: null,
                  change_note: "Original enactment",
                  status: "published",
                  penalty_metadata: null,
                },
              },
              all_versions: [],
              amendments: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText(/Protection of life and personal liberty/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Protection of life and personal liberty/i));

    await waitFor(() => {
      expect(
        screen.getByText(/No person shall be deprived of his life or personal liberty/i)
      ).toBeInTheDocument();
    });
  });

  it("renders judgment search results with court scope, paragraph snippet, and CC BY 4.0 attribution", async () => {
    window.history.pushState({}, "", "/judgments");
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
      if (url.endsWith("/judgments/search")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                  document_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                  court: {
                    id: "cccccccc-cccc-cccc-cccc-cccccccccccc",
                    name: "Supreme Court of India",
                    short_code: "SCI",
                    level: "supreme_court",
                    state: null,
                    official_url: "https://www.sci.gov.in/",
                    binding_scope: "Binding under Article 141",
                  },
                  record_type: "final_judgment",
                  case_title: "Fictional Appellant v. State of Sample",
                  case_number: "Criminal Appeal No. 101 of 2024",
                  neutral_citation: "2024 INSC 501",
                  reported_citation: "(2024) 1 SCC 1",
                  bench: "Division Bench",
                  judges: ["Justice A. Fictional"],
                  decision_date: "2024-08-02",
                  disposal: "Allowed",
                  acts_referenced: [],
                  sections_referenced: ["318"],
                  articles_referenced: ["21"],
                  attribution: "Indian Supreme Court Judgments dataset (Dattam Labs, CC BY 4.0)",
                  verification_status: "published",
                  snippet: "Reasonable nexus test evaluated under Article 21.",
                  matching_para: 2,
                },
              ],
              total: 1,
              page: 1,
              page_size: 20,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText("Fictional Appellant v. State of Sample")).toBeInTheDocument();
      expect(screen.getByText(/\[Para 2\]/i)).toBeInTheDocument();
      expect(screen.getByText(/CC BY 4\.0/i)).toBeInTheDocument();
    });
  });

  it("renders hybrid RAG search on /research separating primary authority from secondary commentary", async () => {
    window.history.pushState({}, "", "/research");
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
      if (url.endsWith("/legal/search") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              analysis: {
                language: "en",
                articles: ["21"],
                sections: [],
                citations: [],
                detected_event_date: null,
                is_criminal_query: true,
                warnings: [
                  "Criminal law transition note: BNS/BNSS/BSA took effect on 2024-07-01. Supply as_of_date to resolve pre- vs post-July 2024 provisions.",
                ],
              },
              hits: [
                {
                  chunk_id: "11111111-1111-1111-1111-111111111111",
                  document_id: "22222222-2222-2222-2222-222222222222",
                  title: "Constitution of India (Official Text)",
                  source_type: "constitution",
                  authority_level: "primary",
                  court_level: null,
                  state: null,
                  heading_path: "Constitution of India > Article 21",
                  provision_number: "21",
                  page_from: null,
                  page_to: null,
                  para_from: null,
                  para_to: null,
                  effective_from: "1950-01-26",
                  effective_to: null,
                  decision_date: null,
                  text: "No person shall be deprived of his life or personal liberty except according to procedure established by law.",
                  score: 1.92,
                  match_sources: ["exact", "keyword", "vector"],
                  source_url: "https://legislative.gov.in/",
                  status: "published",
                  citation_label: null,
                },
                {
                  chunk_id: "33333333-3333-3333-3333-333333333333",
                  document_id: "44444444-4444-4444-4444-444444444444",
                  title: "Textbook Commentary on Article 21",
                  source_type: "commentary",
                  authority_level: "secondary",
                  court_level: null,
                  state: null,
                  heading_path: "Textbook Commentary (pp. 12-12)",
                  provision_number: null,
                  page_from: 12,
                  page_to: 12,
                  para_from: null,
                  para_to: null,
                  effective_from: null,
                  effective_to: null,
                  decision_date: null,
                  text: "Academic commentary explaining procedural fairness under Article 21.",
                  score: 1.15,
                  match_sources: ["keyword", "vector"],
                  source_url: null,
                  status: "published",
                  citation_label: null,
                },
              ],
              warnings: [
                "Criminal law transition note: BNS/BNSS/BSA took effect on 2024-07-01. Supply as_of_date to resolve pre- vs post-July 2024 provisions.",
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    fireEvent.change(screen.getByLabelText(/Legal research query/i), {
      target: { value: "Article 21 personal liberty" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Search Legal Corpus/i }));

    await waitFor(() => {
      expect(screen.getByText(/Primary Legal Authority \(1\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Secondary Books & Commentary \(1\)/i)).toBeInTheDocument();
      expect(screen.getByText("Constitution of India (Official Text)")).toBeInTheDocument();
      expect(screen.getByText("Textbook Commentary on Article 21")).toBeInTheDocument();
      expect(screen.getByText(/2024-07-01/)).toBeInTheDocument();
    });
  });

  it("renders verified citations and structured answer in /assistant after consultation", async () => {
    window.history.pushState({}, "", "/assistant");
    let hasAsked = false;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "advocate@example.com",
                full_name: "Fictional Advocate",
                role: "advocate",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-123",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.includes("/chat/sessions?")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: hasAsked
                ? [
                    {
                      id: "99999999-9999-9999-9999-999999999999",
                      owner_id: "11111111-1111-1111-1111-111111111111",
                      case_id: null,
                      title: "Article 21 personal liberty",
                      as_of_date: null,
                      language: "en",
                      prompt_version: "bharatlaw-legal-qa-v1.0",
                      model_name: "grounded-local-synthesizer",
                      created_at: "2026-12-18T12:00:00Z",
                      updated_at: "2026-12-18T12:00:00Z",
                    },
                  ]
                : [],
              total: hasAsked ? 1 : 0,
              page: 1,
              page_size: 25,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/legal/ask") && init?.method === "POST") {
        hasAsked = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "99999999-9999-9999-9999-999999999999",
              message_id: "88888888-8888-8888-8888-888888888888",
              analysis: {
                language: "en",
                articles: ["21"],
                sections: [],
                citations: [],
                detected_event_date: null,
                is_criminal_query: false,
                warnings: [],
              },
              answer: {
                abstained: false,
                direct_answer: "Article 21 protects life and personal liberty.",
                applicable_provisions: "Article 21 of the Constitution of India.",
                relevant_judgments: "Verified privacy bench decision.",
                current_legal_position: "In force.",
                secondary_commentary: "Commentary explains due process.",
                limitations: "Research aid only.",
                rejected_citations_count: 0,
                unverified_quotes_stripped: 0,
              },
              citations: [
                {
                  chunk_id: "11111111-1111-1111-1111-111111111111",
                  document_id: "22222222-2222-2222-2222-222222222222",
                  title: "Constitution of India (Official Text)",
                  source_type: "constitution",
                  authority_level: "primary",
                  heading_path: "Constitution of India > Article 21",
                  citation_label: null,
                  quoted_text: "No person shall be deprived of his life or personal liberty",
                  quote_verified: true,
                  para_from: null,
                  para_to: null,
                  page_from: null,
                  page_to: null,
                  source_url: "https://legislative.gov.in/",
                },
              ],
              verification_status: "verified",
              warnings: [],
              prompt_version: "bharatlaw-legal-qa-v1.0",
              model_name: "grounded-local-synthesizer",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/chat/sessions/99999999-9999-9999-9999-999999999999")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session: {
                id: "99999999-9999-9999-9999-999999999999",
                owner_id: "11111111-1111-1111-1111-111111111111",
                case_id: null,
                title: "Article 21 personal liberty",
                as_of_date: null,
                language: "en",
                prompt_version: "bharatlaw-legal-qa-v1.0",
                model_name: "grounded-local-synthesizer",
                created_at: "2026-12-18T12:00:00Z",
                updated_at: "2026-12-18T12:00:00Z",
              },
              messages: [
                {
                  id: "77777777-7777-7777-7777-777777777777",
                  session_id: "99999999-9999-9999-9999-999999999999",
                  role: "user",
                  content: "What does Article 21 protect?",
                  structured_answer_json: null,
                  citations_json: null,
                  warnings_json: null,
                  verification_status: "user_query",
                  prompt_version: null,
                  model_name: null,
                  created_at: "2026-12-18T12:00:00Z",
                },
                {
                  id: "88888888-8888-8888-8888-888888888888",
                  session_id: "99999999-9999-9999-9999-999999999999",
                  role: "assistant",
                  content: "Article 21 protects life and personal liberty.",
                  structured_answer_json: {
                    abstained: false,
                    direct_answer: "Article 21 protects life and personal liberty.",
                    applicable_provisions: "Article 21 of the Constitution of India.",
                    relevant_judgments: "Verified privacy bench decision.",
                    current_legal_position: "In force.",
                    secondary_commentary: "Commentary explains due process.",
                    limitations: "Research aid only.",
                    rejected_citations_count: 0,
                    unverified_quotes_stripped: 0,
                  },
                  citations_json: [
                    {
                      chunk_id: "11111111-1111-1111-1111-111111111111",
                      document_id: "22222222-2222-2222-2222-222222222222",
                      title: "Constitution of India (Official Text)",
                      source_type: "constitution",
                      authority_level: "primary",
                      heading_path: "Constitution of India > Article 21",
                      citation_label: null,
                      quoted_text: "No person shall be deprived of his life or personal liberty",
                      quote_verified: true,
                      para_from: null,
                      para_to: null,
                      page_from: null,
                      page_to: null,
                      source_url: "https://legislative.gov.in/",
                    },
                  ],
                  warnings_json: [],
                  verification_status: "verified",
                  prompt_version: "bharatlaw-legal-qa-v1.0",
                  model_name: "grounded-local-synthesizer",
                  created_at: "2026-12-18T12:00:01Z",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByLabelText(/Ask a legal question/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Ask a legal question/i), {
      target: { value: "What does Article 21 protect?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send message/i }));

    await waitFor(() => {
      expect(screen.getByText("Verified")).toBeInTheDocument();
      expect(screen.getByText(/Sources \(1 Primary/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Sources \(1 Primary/i }));
    await waitFor(() => {
      expect(screen.getByText(/Constitution of India > Article 21/i)).toBeInTheDocument();
    });
  });

  it("renders secondary authority notice, published chapters, and metadata-only book status on /books", async () => {
    window.history.pushState({}, "", "/books");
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
      if (url.includes("/books")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                  title: "Fictional Constitutional Commentary",
                  authors: ["Prof. Fictional"],
                  publisher: "Academic Press",
                  isbn: "978-81-0000-001-1",
                  subject_category: "constitutional_law",
                  language: "en",
                  source_type: "book",
                  authority_level: "secondary",
                  description: null,
                  status: "published",
                  editions: [
                    {
                      id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                      book_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                      document_id: "cccccccc-cccc-cccc-cccc-cccccccccccc",
                      edition_label: "4th Edition",
                      publication_year: 2024,
                      publication_date: null,
                      last_verified_date: "2026-12-18",
                      isbn: "978-81-0000-001-1",
                      is_current_edition: true,
                      ingest_status: "published",
                      licences: [
                        {
                          id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
                          edition_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                          licence_type: "open_access_cc",
                          holder_name: "CC BY 4.0",
                          permission_document_key: null,
                          permission_note: null,
                          redistributable: true,
                          approved_for_ingestion: true,
                          verified_at: "2026-12-18T10:00:00Z",
                          valid_until: null,
                        },
                      ],
                      chapters_count: 1,
                    },
                  ],
                  created_at: "2026-12-18T10:00:00Z",
                  updated_at: "2026-12-18T10:00:00Z",
                },
                {
                  id: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
                  title: "Restricted Copyrighted Commentary",
                  authors: ["Restricted Author"],
                  publisher: "Commercial Press",
                  isbn: null,
                  subject_category: "criminal_law",
                  language: "en",
                  source_type: "commentary",
                  authority_level: "secondary",
                  description: null,
                  status: "metadata_only",
                  editions: [],
                  created_at: "2026-12-18T10:00:00Z",
                  updated_at: "2026-12-18T10:00:00Z",
                },
              ],
              total: 2,
              page: 1,
              page_size: 20,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.includes("/academic-publications")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText(/Secondary Legal Authority Notice/i)).toBeInTheDocument();
      expect(screen.getByText("Fictional Constitutional Commentary")).toBeInTheDocument();
      expect(screen.getByText("Restricted Copyrighted Commentary")).toBeInTheDocument();
      expect(screen.getByText(/Metadata Only \(Licence Required\)/i)).toBeInTheDocument();
    });
  });

  it("renders private case workspace epistemic facts, chronology, and evidence status on /cases/:caseId", async () => {
    window.history.pushState({}, "", "/cases/55555555-5555-5555-5555-555555555555");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "litigant@example.com",
                full_name: "Fictional Litigant",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-123",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/cases/55555555-5555-5555-5555-555555555555")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              case: {
                id: "55555555-5555-5555-5555-555555555555",
                owner_id: "11111111-1111-1111-1111-111111111111",
                title: "Fictional Private Writ Workspace",
                category: "criminal",
                user_role: "petitioner",
                court_name: "High Court",
                state: "Maharashtra",
                case_number: null,
                current_stage: "Bail",
                incident_date: "2024-08-10",
                filing_date: null,
                summary: "Summary",
                relief_sought: "Bail",
                status: "active",
                created_at: "2026-12-18T10:00:00Z",
                updated_at: "2026-12-18T10:00:00Z",
              },
              parties: [],
              documents: [],
              facts: [
                {
                  id: "f1",
                  case_id: "55555555-5555-5555-5555-555555555555",
                  source_document_id: null,
                  page_number: 2,
                  fact_category: "court_found",
                  fact_text: "Court found that statutory notice was issued.",
                  source_quote: null,
                  verified_by_user: false,
                  user_note: null,
                },
                {
                  id: "f2",
                  case_id: "55555555-5555-5555-5555-555555555555",
                  source_document_id: null,
                  page_number: 1,
                  fact_category: "user_alleged",
                  fact_text: "Petitioner alleges delayed registration.",
                  source_quote: null,
                  verified_by_user: true,
                  user_note: null,
                },
              ],
              issues: [],
              events: [
                {
                  id: "e1",
                  case_id: "55555555-5555-5555-5555-555555555555",
                  source_document_id: null,
                  page_number: 1,
                  event_date: "2024-08-10",
                  date_label: "2024-08-10",
                  event_type: "incident",
                  title: "Recorded Incident Date",
                  description: "Intake record",
                  verification_status: "confirmed",
                },
              ],
              evidence: [
                {
                  id: "ev1",
                  case_id: "55555555-5555-5555-5555-555555555555",
                  case_document_id: null,
                  title: "Copy of FIR",
                  evidence_type: "fir",
                  document_date: null,
                  source_party: null,
                  relevant_pages: null,
                  legal_issue_supported: null,
                  evidence_status: "missing",
                  notes: "Upload FIR copy.",
                },
              ],
              latest_analysis: {
                id: "a1",
                case_id: "55555555-5555-5555-5555-555555555555",
                status: "completed",
                criminal_regime: "new_codes",
                applicable_codes_json: ["Bharatiya Nyaya Sanhita, 2023 (BNS)"],
                claims_json: [],
                defences_json: [],
                relief_requested_json: [],
                missing_information_json: ["FIR copy missing"],
                summary_text: "Structured analysis complete.",
                analysis_warnings_json: [],
                created_at: "2026-12-18T10:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText("Fictional Private Writ Workspace")).toBeInTheDocument();
      expect(screen.getByText(/Bharatiya Nyaya Sanhita, 2023/i)).toBeInTheDocument();
      expect(screen.getByText(/Court found that statutory notice was issued/i)).toBeInTheDocument();
      expect(screen.getByText(/Copy of FIR/i)).toBeInTheDocument();
    });
  });

  it("renders balanced favourable and adverse similar cases and strategy on /cases/:caseId", async () => {
    window.history.pushState({}, "", "/cases/55555555-5555-5555-5555-555555555555");
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "litigant@example.com",
                full_name: "Fictional Litigant",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-123",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/cases/55555555-5555-5555-5555-555555555555")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              case: {
                id: "55555555-5555-5555-5555-555555555555",
                owner_id: "11111111-1111-1111-1111-111111111111",
                title: "Phase 9 Workspace",
                category: "criminal",
                user_role: "accused",
                court_name: "High Court",
                state: "Maharashtra",
                case_number: null,
                current_stage: "Bail",
                incident_date: "2024-08-15",
                filing_date: null,
                summary: "Summary",
                relief_sought: "Bail",
                status: "active",
                created_at: "2026-12-18T10:00:00Z",
                updated_at: "2026-12-18T10:00:00Z",
              },
              parties: [],
              documents: [],
              facts: [],
              issues: [],
              events: [],
              evidence: [],
              latest_analysis: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/similar-cases") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              case_id: "55555555-5555-5555-5555-555555555555",
              favourable: [
                {
                  id: "s1",
                  judgment_id: "j1",
                  case_title: "Favourable Bail Ruling",
                  neutral_citation: "2024 INSC 201",
                  decision_date: "2024-09-10",
                  disposal: "Allowed",
                  outcome_bucket: "favourable",
                  similarity_score: 0.72,
                  similarities: ["Shared Section 318"],
                  differences: [],
                  arguments_accepted: ["Delay in notice"],
                  arguments_rejected: [],
                  relevant_paragraphs: [1],
                  subsequent_treatment_summary: "No adverse subsequent treatment recorded.",
                },
              ],
              unfavourable: [
                {
                  id: "s2",
                  judgment_id: "j2",
                  case_title: "Adverse Custody Ruling",
                  neutral_citation: "2024 INSC 305",
                  decision_date: "2024-09-15",
                  disposal: "Dismissed",
                  outcome_bucket: "unfavourable",
                  similarity_score: 0.68,
                  similarities: ["Shared Section 318"],
                  differences: [],
                  arguments_accepted: [],
                  arguments_rejected: ["Custody argument rejected"],
                  relevant_paragraphs: [2],
                  subsequent_treatment_summary: "No adverse subsequent treatment recorded.",
                },
              ],
              mixed: [],
              disclaimer: "Similarity scores never represent probability of success.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Discover Similar Cases/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Discover Similar Cases/i }));

    await waitFor(() => {
      expect(screen.getByText(/Favourable Precedents \(1\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Unfavourable \(Adverse\) Precedents \(1\)/i)).toBeInTheDocument();
      expect(screen.getByText("Favourable Bail Ruling")).toBeInTheDocument();
      expect(screen.getByText("Adverse Custody Ruling")).toBeInTheDocument();
    });
  });

  it("Phase 10 case workspace generates a PDF report template and shows download link", async () => {
    window.history.pushState({}, "", "/cases/55555555-5555-5555-5555-555555555555");
    let hasGenerated = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "advocate@example.com",
                full_name: "Advocate Priya",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-456",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/cases/55555555-5555-5555-5555-555555555555")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              case: {
                id: "55555555-5555-5555-5555-555555555555",
                owner_id: "11111111-1111-1111-1111-111111111111",
                title: "Bail Matter Report Check",
                category: "criminal",
                user_role: "accused",
                court_name: "Bombay High Court",
                state: "Maharashtra",
                case_number: "BA 102/2026",
                current_stage: "Bail",
                incident_date: "2024-08-15",
                filing_date: null,
                summary: "Summary",
                relief_sought: "Bail",
                status: "active",
                created_at: "2026-12-18T10:00:00Z",
                updated_at: "2026-12-18T10:00:00Z",
              },
              parties: [],
              documents: [],
              facts: [],
              issues: [],
              events: [],
              evidence: [],
              latest_analysis: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (
        url.endsWith("/cases/55555555-5555-5555-5555-555555555555/reports") &&
        init?.method === "POST"
      ) {
        hasGenerated = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "77777777-7777-7777-7777-777777777777",
              case_id: "55555555-5555-5555-5555-555555555555",
              report_type: "risk_and_penalty",
              title: "Risk & Penalty Assessment — Bail Matter Report Check",
              language: "hi",
              status: "completed",
              sha256: "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
              file_size_bytes: 4210,
              page_count: 3,
              error_message: null,
              created_at: "2026-12-18T14:00:00Z",
              updated_at: "2026-12-18T14:00:00Z",
            }),
            { status: 201, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/cases/55555555-5555-5555-5555-555555555555/reports")) {
        return Promise.resolve(
          new Response(
            JSON.stringify(
              hasGenerated
                ? [
                    {
                      id: "77777777-7777-7777-7777-777777777777",
                      case_id: "55555555-5555-5555-5555-555555555555",
                      report_type: "risk_and_penalty",
                      title: "Risk & Penalty Assessment — Bail Matter Report Check",
                      language: "hi",
                      status: "completed",
                      sha256: "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
                      file_size_bytes: 4210,
                      page_count: 3,
                      error_message: null,
                      created_at: "2026-12-18T14:00:00Z",
                      updated_at: "2026-12-18T14:00:00Z",
                    },
                  ]
                : []
            ),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Generate PDF Report/i })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Report Template/i), {
      target: { value: "risk_and_penalty" },
    });
    fireEvent.change(screen.getByLabelText(/Document Language/i), {
      target: { value: "hi" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Generate PDF Report/i }));

    await waitFor(() => {
      expect(screen.getByText(/Risk & Penalty Assessment — Bail Matter Report Check/i)).toBeInTheDocument();
      const downloadLink = screen.getByRole("link", { name: /Download PDF/i });
      expect(downloadLink).toHaveAttribute(
        "href",
        expect.stringContaining("/cases/55555555-5555-5555-5555-555555555555/reports/77777777-7777-7777-7777-777777777777/download")
      );
    });
  });

  it("Phase 11 dashboard renders DPDP inventory, triggers export, and supports guarded erasure", async () => {
    window.history.pushState({}, "", "/dashboard");
    let erased = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me") && init?.method === "DELETE") {
        erased = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              message: "Account and all associated private workspaces, files, and chats permanently erased.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/auth/me")) {
        if (erased) {
          return Promise.resolve(
            new Response(
              JSON.stringify({ code: "unauthorized", message: "Signed out", request_id: "r1" }),
              { status: 401, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "dpdp.ui@example.com",
                full_name: "DPDP User",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-789",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/auth/me/privacy-summary")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user_id: "11111111-1111-1111-1111-111111111111",
              email: "dpdp.ui@example.com",
              online_notice_accepted_at: "2026-12-18T09:00:00Z",
              cases_count: 2,
              case_documents_count: 4,
              case_reports_count: 1,
              chat_sessions_count: 3,
              chat_messages_count: 6,
              audit_events_count: 8,
              retention_policy_summary: "Owner isolated",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/auth/me/export")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              exported_at: "2026-12-18T18:00:00Z",
              schema_version: "1.0",
              account: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "dpdp.ui@example.com",
                full_name: "DPDP User",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              online_notice_accepted_at: "2026-12-18T09:00:00Z",
              privacy_summary: {
                user_id: "11111111-1111-1111-1111-111111111111",
                email: "dpdp.ui@example.com",
                online_notice_accepted_at: "2026-12-18T09:00:00Z",
                cases_count: 2,
                case_documents_count: 4,
                case_reports_count: 1,
                chat_sessions_count: 3,
                chat_messages_count: 6,
                audit_events_count: 8,
                retention_policy_summary: "Owner isolated",
              },
              cases: [{ id: "c1", title: "DPDP Case 1" }],
              chat_sessions: [],
              disclosures: ["Credentials excluded"],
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
              llm_mode: "self-hosted",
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
      expect(screen.getByText(/DPDP Data Privacy, Portability Export/i)).toBeInTheDocument();
      expect(screen.getByText(/Uploaded Case Files:/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Download My Data \(DPDP Export\)/i }));

    await waitFor(() => {
      expect(screen.getByText(/DPDP export ready \(1 private cases/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Erase Account & Data/i }));
    fireEvent.change(screen.getByLabelText(/Confirm Current Password/i), {
      target: { value: "CitizenStrongPass123" },
    });
    fireEvent.change(screen.getByLabelText(/ERASE MY DATA/i), {
      target: { value: "ERASE MY DATA" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Confirm Permanent Erasure/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign In/i })).toBeInTheDocument();
    });
  });

  it("Phase 12 admin updates blocks regular users with 403 and lets admins build/verify signed packages", async () => {
    window.history.pushState({}, "", "/admin/updates");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "citizen@example.com",
                full_name: "Citizen",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-u",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    const { unmount } = render(<App queryClient={createQueryClient(false)} />);
    await waitFor(() => {
      expect(screen.getByText(/403 — Access Denied/i)).toBeInTheDocument();
    });
    unmount();

    let builtPkg = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "22222222-2222-2222-2222-222222222222",
                email: "admin@example.com",
                full_name: "Super Admin",
                role: "admin",
                status: "active",
                mfa_enabled: true,
                email_verified_at: "2026-12-18T10:00:00Z",
                created_at: "2026-12-18T09:00:00Z",
              },
              csrf_token: "csrf-admin",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/admin/updates/runs")) {
        return Promise.resolve(new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      if (url.endsWith("/admin/models")) {
        return Promise.resolve(new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      if (url.endsWith("/admin/packages/build") && init?.method === "POST") {
        builtPkg = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "pkg-1",
              package_id: "bharatlaw-kb-20261219-abc123",
              version: "1.0.0",
              edition_compatibility: "online-v1/windows-offline-v1",
              status: "signed",
              document_count: 5,
              chunk_count: 20,
              bundle_size_bytes: 12000,
              bundle_sha256: "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
              manifest_sha256: "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
              signature_algorithm: "ed25519",
              signature_b64: "sig==",
              public_key_b64: "pub==",
              published_at: "2026-12-19T00:00:00Z",
              revoked_reason: null,
              created_at: "2026-12-19T00:00:00Z",
            }),
            { status: 201, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/admin/packages")) {
        return Promise.resolve(
          new Response(
            JSON.stringify(
              builtPkg
                ? [
                    {
                      id: "pkg-1",
                      package_id: "bharatlaw-kb-20261219-abc123",
                      version: "1.0.0",
                      edition_compatibility: "online-v1/windows-offline-v1",
                      status: "signed",
                      document_count: 5,
                      chunk_count: 20,
                      bundle_size_bytes: 12000,
                      bundle_sha256: "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789",
                      manifest_sha256: "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
                      signature_algorithm: "ed25519",
                      signature_b64: "sig==",
                      public_key_b64: "pub==",
                      published_at: "2026-12-19T00:00:00Z",
                      revoked_reason: null,
                      created_at: "2026-12-19T00:00:00Z",
                    },
                  ]
                : []
            ),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/updates/packages/pkg-1/verify") && init?.method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              package_id: "bharatlaw-kb-20261219-abc123",
              valid: true,
              signature_valid: true,
              manifest_hash_valid: true,
              bundle_hash_valid: true,
              chunks_hash_valid: true,
              verified_documents: 5,
              errors: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Build & Sign Package/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Build & Sign Package/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/bharatlaw-kb-20261219-abc123/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByRole("button", { name: /Verify Signature/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Verify Signature/i }));

    await waitFor(() => {
      expect(screen.getByText(/Verified Ed25519 \+ SHA-256 \(5 docs\)/i)).toBeInTheDocument();
    });
  });

  it("Phase 13 /offline renders Windows 11 local diagnostics and setup instructions", async () => {
    window.history.pushState({}, "", "/offline");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ code: "unauthenticated", message: "Not logged in", request_id: "r1" }),
            { status: 401, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/offline/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              app_mode: "offline",
              offline_ready: true,
              database_backend: "sqlite",
              storage_backend: "local",
              vector_backend: "local-persistent-json",
              offline_data_dir: "C:\\BharatLaw\\data\\offline",
              llm_provider: "ollama",
              llm_base_url: "http://127.0.0.1:11434",
              ollama_reachable: false,
              ollama_models: [],
              published_documents_count: 3,
              tauri_scaffold_present: true,
              desktop_binary_note: "Tauri 2 Windows 11 scaffold ready.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText(/Download & Run BharatLaw AI Locally/i)).toBeInTheDocument();
      expect(screen.getByText(/Active Mode: OFFLINE/i)).toBeInTheDocument();
      expect(screen.getByText(/local-persistent-json/i)).toBeInTheDocument();
      expect(screen.getByText(/Download Windows Installer \(\.exe \/ \.msi\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Setup Scripts \(\.zip\)/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Download Windows Installer/i })).toHaveAttribute(
        "href",
        "https://github.com/mukundkhandelwal463/Law_AI/releases/latest"
      );
      expect(screen.getAllByText(/8–16 GB RAM/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/bharatlaw-legal-v3/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("loads and renders saved workflow_brief chat history without going blank", async () => {
    window.history.pushState({}, "", "/assistant?session=sess-brief-1");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              user: {
                id: "11111111-1111-1111-1111-111111111111",
                email: "advocate@example.com",
                full_name: "Test Advocate",
                role: "user",
                status: "active",
                mfa_enabled: false,
                email_verified_at: "2026-12-01T00:00:00Z",
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-1",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.includes("/chat/sessions?")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "sess-brief-1",
                  owner_id: "11111111-1111-1111-1111-111111111111",
                  case_id: null,
                  title: "Saved Case 3 Brief",
                  as_of_date: null,
                  language: "en",
                  prompt_version: "bharatlaw-workflow-v2",
                  model_name: "offline-rag",
                  created_at: "2026-12-25T18:00:00Z",
                  updated_at: "2026-12-25T18:00:00Z",
                },
              ],
              total: 1,
              page: 1,
              page_size: 25,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/chat/sessions/sess-brief-1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session: {
                id: "sess-brief-1",
                owner_id: "11111111-1111-1111-1111-111111111111",
                case_id: null,
                title: "Saved Case 3 Brief",
                as_of_date: null,
                language: "en",
                prompt_version: "bharatlaw-workflow-v2",
                model_name: "offline-rag",
                created_at: "2026-12-25T18:00:00Z",
                updated_at: "2026-12-25T18:00:00Z",
              },
              messages: [
                {
                  id: "m-user-1",
                  session_id: "sess-brief-1",
                  role: "user",
                  content: "[Case PDF: Case3_Hard_Arrest_Default_Bail.pdf] Analyze facts.",
                  structured_answer_json: null,
                  citations_json: null,
                  warnings_json: null,
                  verification_status: "user_query",
                  prompt_version: null,
                  model_name: null,
                  created_at: "2026-12-25T18:00:00Z",
                },
                {
                  id: "m-asst-1",
                  session_id: "sess-brief-1",
                  role: "assistant",
                  content: "Case Brief: Case 3",
                  structured_answer_json: {
                    __kind: "workflow_brief",
                    user_prompt: "",
                    attached_filename: "Case3_Hard_Arrest_Default_Bail.pdf",
                    workflow: {
                      run_id: "run-1234",
                      session_id: "sess-brief-1",
                      intake: {
                        title: "Case 3 (Hard): Arrest & Default Bail",
                        cleaned_summary: "Summary",
                        incident_date: "2024-01-01",
                        incident_date_source: "range",
                        criminal_regime: "MIXED_TRANSITION",
                        regime_explanation: "Mixed IPC/BNS",
                        legal_domains: ["criminal_procedure"],
                        detected_issues: ["Default bail"],
                        sub_queries: ["default bail"],
                        missing_facts: [],
                        uploaded_pdf_filename: "Case3_Hard_Arrest_Default_Bail.pdf",
                        uploaded_pdf_pages: 2,
                        prompt_injection_warning: false,
                        warnings: [],
                      },
                      analysis: {
                        model_name: "offline-rag",
                        verification_status: "rag_grounded_verified",
                        abstained: false,
                        executive_summary: "Analyzed under MIXED_TRANSITION.",
                        substantive_laws: "IPC/BNS",
                        procedural_analysis: "BNSS 187(3)",
                        evidence_analysis: "BSA 63",
                        defenses_and_remedies: "Enforce 60-day default bail",
                        limitations: "Research aid only",
                        qualitative_strength: "insufficient_information",
                        strength_explanation: "Missing records.",
                        numeric_win_probability: null,
                        win_probability_policy: "No win %.",
                        question_answers: [
                          {
                            number: 1,
                            question: "Was arrest lawful?",
                            answer: "~30.0 hours exceeded 24-hour rule.",
                            basis_citations: ["Art. 22(2)"],
                            answered_from_sources: true,
                          },
                        ],
                        statutory_deadlines: [],
                        required_documents: ["Arrest memo"],
                        strategy_roadmap: [],
                        similar_cases_favourable: [],
                        similar_cases_unfavourable: [],
                        similar_cases_mixed: [],
                        licensed_book_chapters: [],
                        book_library_note: "0 books",
                        citations: [],
                        rejected_citations_count: 0,
                        unverified_quotes_stripped: 0,
                        warnings: [],
                      },
                      flowcharts: [],
                      disclaimer: "Research aid only.",
                    },
                  },
                  citations_json: null,
                  warnings_json: null,
                  verification_status: "rag_grounded_verified",
                  prompt_version: "bharatlaw-workflow-v2",
                  model_name: "offline-rag",
                  created_at: "2026-12-25T18:00:01Z",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });

    render(<App queryClient={createQueryClient(false)} />);

    await waitFor(() => {
      expect(screen.getByText(/Case 3 \(Hard\): Arrest & Default Bail/i)).toBeInTheDocument();
      expect(screen.getByText(/~30\.0 hours exceeded 24-hour rule\./i)).toBeInTheDocument();
    });
  });

  it("renders public /website landing page with Online Mode and GitHub Releases download links", async () => {
    window.history.pushState({}, "", "/website");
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
              environment: "production",
              timestamp: "2026-12-26T10:00:00Z",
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
                constitution_articles: 395,
                legislation_acts: 18,
                judgments: 481,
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
      expect(
        screen.getByRole("heading", {
          name: /Indian Legal Research & Case Briefs — Online or Fully Offline/i,
        })
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Open Online Workspace/i })).toHaveAttribute(
        "href",
        "/assistant"
      );
      expect(screen.getByRole("link", { name: /Windows 11 App/i })).toHaveAttribute(
        "href",
        "https://github.com/mukundkhandelwal463/Law_AI/releases/latest"
      );
      expect(screen.getByRole("link", { name: /Download Ollama for Windows/i })).toHaveAttribute(
        "href",
        "https://ollama.com/download/windows"
      );
      expect(screen.getByText("481")).toBeInTheDocument();
    });
  });
});
