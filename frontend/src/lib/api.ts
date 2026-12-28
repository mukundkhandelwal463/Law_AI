import { z } from "zod";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export const AdapterHealthSchema = z.object({
  status: z.string(),
  backend: z.string(),
  detail: z.string().nullable().optional(),
});

export const HealthResponseSchema = z.object({
  status: z.literal("ok"),
  app: z.string(),
  version: z.string(),
  environment: z.string(),
  timestamp: z.string(),
});

export const ReadinessResponseSchema = z.object({
  status: z.enum(["ready", "degraded"]),
  checks: z.record(AdapterHealthSchema),
  timestamp: z.string(),
});

export const ModuleStatusSchema = z.object({
  key: z.string(),
  name: z.string(),
  phase: z.number(),
  status: z.enum(["active", "planned"]),
  summary: z.string(),
});

export const SystemStatusResponseSchema = z.object({
  app: z.string(),
  version: z.string(),
  edition: z.enum(["online", "offline"]),
  offline_ready_architecture: z.boolean(),
  llm_mode: z.string(),
  corpus_counts: z.object({
    constitution_articles: z.number(),
    legislation_acts: z.number(),
    judgments: z.number(),
    books: z.number(),
  }),
  modules: z.array(ModuleStatusSchema),
  disclosures: z.array(z.string()),
});

export const UserRoleSchema = z.enum(["user", "advocate", "reviewer", "admin", "super_admin"]);
export const UserStatusSchema = z.enum(["pending_verification", "active", "suspended"]);

export const UserPublicSchema = z.object({
  id: z.string(),
  email: z.string().email(),
  full_name: z.string(),
  role: UserRoleSchema,
  status: UserStatusSchema,
  mfa_enabled: z.boolean(),
  email_verified_at: z.string().nullable(),
  created_at: z.string(),
});

export const AuthSessionResponseSchema = z.object({
  user: UserPublicSchema,
  csrf_token: z.string(),
});

export const SignupResponseSchema = z.object({
  user: UserPublicSchema,
  email_verification_sent: z.boolean(),
  delivery_mode: z.string(),
  message: z.string(),
});

export const MessageResponseSchema = z.object({
  message: z.string(),
});

export const MFASetupResponseSchema = z.object({
  secret: z.string(),
  provisioning_uri: z.string(),
});

export const AdminOverviewSchema = z.object({
  total_users: z.number(),
  active_users: z.number(),
  pending_verifications: z.number(),
  active_sessions: z.number(),
  audit_events_count: z.number(),
  admin_mfa_enabled_count: z.number(),
});

export const PaginatedUsersSchema = z.object({
  items: z.array(UserPublicSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const AuditLogItemSchema = z.object({
  id: z.string(),
  actor_id: z.string().nullable(),
  action: z.string(),
  entity: z.string(),
  entity_id: z.string().nullable(),
  before_json: z.record(z.unknown()).nullable(),
  after_json: z.record(z.unknown()).nullable(),
  request_id: z.string(),
  created_at: z.string(),
});

export const PaginatedAuditLogsSchema = z.object({
  items: z.array(AuditLogItemSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const SourceKindSchema = z.enum([
  "official",
  "open_archive",
  "third_party",
  "licensed_book",
]);
export const DocumentTypeSchema = z.enum([
  "constitution",
  "legislation",
  "judgment",
  "court_order",
  "notification",
  "book",
  "commentary",
  "academic_paper",
]);
export const AuthorityLevelSchema = z.enum(["primary", "secondary"]);
export const DocumentStatusSchema = z.enum([
  "uploaded",
  "extracted",
  "ocr_required",
  "in_review",
  "approved",
  "published",
  "superseded",
  "withdrawn",
  "rejected",
]);

export const SourceSchema = z.object({
  id: z.string(),
  name: z.string(),
  source_kind: SourceKindSchema,
  base_url: z.string(),
  licence: z.string(),
  terms_note: z.string().nullable(),
  requires_permission_record: z.boolean(),
  last_checked: z.string().nullable(),
  is_active: z.boolean(),
  created_at: z.string(),
});

export const PaginatedSourcesSchema = z.object({
  items: z.array(SourceSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const IngestionJobSchema = z.object({
  id: z.string(),
  document_id: z.string(),
  stage: z.string(),
  status: z.enum(["pending", "running", "completed", "needs_ocr", "failed"]),
  error: z.string().nullable(),
  attempts: z.number(),
  started_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  created_at: z.string(),
});

export const IngestionJobWithDocSchema = IngestionJobSchema.extend({
  document_title: z.string(),
  document_type: DocumentTypeSchema,
  document_status: DocumentStatusSchema,
  ocr_used: z.boolean(),
  ocr_confidence: z.number().nullable(),
});

export const PaginatedJobsSchema = z.object({
  items: z.array(IngestionJobWithDocSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const ReviewRecordSchema = z.object({
  id: z.string(),
  document_id: z.string(),
  reviewer_id: z.string().nullable(),
  decision: z.string(),
  notes: z.string().nullable(),
  reviewed_metadata: z.record(z.unknown()).nullable(),
  created_at: z.string(),
});

export const DocumentSummarySchema = z.object({
  id: z.string(),
  source_id: z.string(),
  doc_type: DocumentTypeSchema,
  authority_level: AuthorityLevelSchema,
  title: z.string(),
  language: z.string(),
  original_filename: z.string(),
  mime_type: z.string(),
  file_size_bytes: z.number(),
  sha256: z.string(),
  source_url: z.string().nullable(),
  retrieved_at: z.string(),
  status: DocumentStatusSchema,
  version: z.number(),
  supersedes_document_id: z.string().nullable(),
  page_count: z.number().nullable(),
  ocr_used: z.boolean(),
  ocr_confidence: z.number().nullable(),
  extraction_warnings: z.array(z.string()).nullable(),
  published_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const DocumentDetailSchema = DocumentSummarySchema.extend({
  extracted_text: z.string().nullable(),
  metadata_json: z.record(z.unknown()).nullable(),
  jobs: z.array(IngestionJobSchema),
  reviews: z.array(ReviewRecordSchema),
});

export const PaginatedDocumentsSchema = z.object({
  items: z.array(DocumentSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const DocumentUploadResponseSchema = z.object({
  document: DocumentSummarySchema,
  job: IngestionJobSchema,
});

export const ActKindSchema = z.enum([
  "constitution",
  "central_act",
  "state_act",
  "rules",
  "ordinance",
]);
export const JurisdictionLevelSchema = z.enum(["central", "state"]);
export const ActStatusSchema = z.enum([
  "in_review",
  "approved",
  "published",
  "repealed",
  "superseded",
  "withdrawn",
]);
export const ProvisionKindSchema = z.enum([
  "part",
  "chapter",
  "article",
  "section",
  "subsection",
  "proviso",
  "explanation",
  "illustration",
  "schedule",
]);

export const ProvisionVersionSchema = z.object({
  id: z.string(),
  provision_id: z.string(),
  version_number: z.number(),
  text: z.string(),
  effective_from: z.string().nullable(),
  effective_to: z.string().nullable(),
  amended_by_document_id: z.string().nullable(),
  change_note: z.string().nullable(),
  status: z.string(),
  penalty_metadata: z.record(z.unknown()).nullable(),
});

export const ResolvedProvisionSchema = z.object({
  id: z.string(),
  act_id: z.string(),
  kind: ProvisionKindSchema,
  number: z.string(),
  heading: z.string(),
  parent_id: z.string().nullable(),
  sort_order: z.number(),
  historical_status: z.string(),
  date_warning: z.string().nullable(),
  resolved_version: ProvisionVersionSchema.nullable(),
});

export const AmendmentSchema = z.object({
  id: z.string(),
  target_act_id: z.string(),
  amending_document_id: z.string().nullable(),
  title: z.string(),
  amending_act_number: z.string().nullable(),
  enactment_date: z.string().nullable(),
  commencement_date: z.string().nullable(),
  summary: z.string().nullable(),
  affected_provisions: z.array(z.string()).nullable(),
  created_at: z.string(),
});

export const NotificationSchema = z.object({
  id: z.string(),
  act_id: z.string().nullable(),
  notification_number: z.string(),
  title: z.string(),
  issued_by: z.string(),
  publication_date: z.string().nullable(),
  effective_date: z.string().nullable(),
  summary: z.string().nullable(),
  official_url: z.string().nullable(),
});

export const ActSummarySchema = z.object({
  id: z.string(),
  document_id: z.string().nullable(),
  short_title: z.string(),
  act_number: z.string().nullable(),
  year: z.number(),
  kind: ActKindSchema,
  jurisdiction: JurisdictionLevelSchema,
  state: z.string().nullable(),
  enactment_date: z.string().nullable(),
  assent_date: z.string().nullable(),
  publication_date: z.string().nullable(),
  commencement_date: z.string().nullable(),
  repeal_date: z.string().nullable(),
  official_source_url: z.string().nullable(),
  status: ActStatusSchema,
});

export const PaginatedActsSchema = z.object({
  items: z.array(ActSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const ActDetailSchema = z.object({
  act: ActSummarySchema,
  as_of_date: z.string().nullable(),
  provisions: z.array(ResolvedProvisionSchema),
  amendments: z.array(AmendmentSchema),
  notifications: z.array(NotificationSchema),
});

export const ConstitutionArticleDetailSchema = z.object({
  act: ActSummarySchema,
  as_of_date: z.string().nullable(),
  article: ResolvedProvisionSchema,
  all_versions: z.array(ProvisionVersionSchema),
  amendments: z.array(AmendmentSchema),
});

export const ProvisionComparisonSchema = z.object({
  provision_id: z.string(),
  number: z.string(),
  heading: z.string(),
  from_date: z.string(),
  to_date: z.string(),
  from_resolution: ResolvedProvisionSchema,
  to_resolution: ResolvedProvisionSchema,
  text_changed: z.boolean(),
});

export const CriminalCodeCheckSchema = z.object({
  event_date: z.string().nullable(),
  regime: z.string(),
  applicable_codes: z.array(z.string()),
  superseded_codes: z.array(z.string()),
  transition_date: z.string(),
  guidance: z.string(),
  requires_event_date: z.boolean(),
});

export const ParseDocumentToActResponseSchema = z.object({
  act: ActSummarySchema,
  provisions_created: z.number(),
  warnings: z.array(z.string()),
});

export const CourtLevelSchema = z.enum([
  "supreme_court",
  "high_court",
  "district_court",
  "tribunal",
]);
export const JudgmentRecordTypeSchema = z.enum([
  "final_judgment",
  "interim_order",
  "daily_order",
]);
export const TreatmentRelationSchema = z.enum([
  "followed",
  "distinguished",
  "overruled",
  "reversed",
  "affirmed",
  "referred_to_larger_bench",
  "applied",
  "considered",
  "not_followed",
]);

export const CourtSchema = z.object({
  id: z.string(),
  name: z.string(),
  short_code: z.string(),
  level: CourtLevelSchema,
  state: z.string().nullable(),
  official_url: z.string().nullable(),
  binding_scope: z.string(),
});

export const JudgmentParagraphSchema = z.object({
  id: z.string(),
  para_number: z.number(),
  page_number: z.number().nullable(),
  text: z.string(),
});

export const CitationSchema = z.object({
  id: z.string(),
  from_document_id: z.string(),
  to_document_id: z.string().nullable(),
  to_provision_id: z.string().nullable(),
  cited_label: z.string(),
  para_number: z.number().nullable(),
});

export const TreatmentSchema = z.object({
  id: z.string(),
  judgment_id: z.string(),
  earlier_judgment_id: z.string(),
  relation: TreatmentRelationSchema,
  evidence_para: z.number(),
  evidence_quote: z.string().nullable(),
  verified_by_id: z.string().nullable(),
  verified_at: z.string().nullable(),
  related_case_title: z.string().nullable().optional(),
  related_citation: z.string().nullable().optional(),
});

export const JudgmentSummarySchema = z.object({
  id: z.string(),
  document_id: z.string(),
  court: CourtSchema,
  record_type: JudgmentRecordTypeSchema,
  case_title: z.string(),
  case_number: z.string(),
  neutral_citation: z.string().nullable(),
  reported_citation: z.string().nullable(),
  bench: z.string().nullable(),
  judges: z.array(z.string()),
  decision_date: z.string().nullable(),
  disposal: z.string().nullable(),
  acts_referenced: z.array(z.string()),
  sections_referenced: z.array(z.string()),
  articles_referenced: z.array(z.string()),
  attribution: z.string().nullable(),
  verification_status: z.string(),
  snippet: z.string(),
  matching_para: z.number().nullable(),
});

export const JudgmentDetailSchema = JudgmentSummarySchema.extend({
  source_url: z.string().nullable(),
  sha256: z.string(),
  pdf_url: z.string(),
  ai_summary: z.string().nullable(),
  paragraphs: z.array(JudgmentParagraphSchema),
  citations: z.array(CitationSchema),
  treatments_given: z.array(TreatmentSchema),
  treatments_received: z.array(TreatmentSchema),
});

export const PaginatedJudgmentsSchema = z.object({
  items: z.array(JudgmentSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const SimilarJudgmentsSchema = z.object({
  items: z.array(
    z.object({
      judgment: JudgmentSummarySchema,
      comparison_factors: z.array(z.string()),
    })
  ),
});

export const BatchImportResponseSchema = z.object({
  source_name: z.string(),
  year_filter: z.number().nullable(),
  processed_count: z.number(),
  skipped_count: z.number(),
  failed_count: z.number(),
  last_cursor: z.string().nullable(),
  checkpoint_id: z.string(),
  errors: z.array(z.string()),
});

export const QueryAnalysisSchema = z.object({
  language: z.string(),
  articles: z.array(z.string()),
  sections: z.array(z.string()),
  citations: z.array(z.string()),
  detected_event_date: z.string().nullable(),
  is_criminal_query: z.boolean(),
  warnings: z.array(z.string()),
});

export const RetrievalHitSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  title: z.string(),
  source_type: z.string(),
  authority_level: z.string(),
  court_level: z.string().nullable(),
  state: z.string().nullable(),
  heading_path: z.string(),
  provision_number: z.string().nullable(),
  page_from: z.number().nullable(),
  page_to: z.number().nullable(),
  para_from: z.number().nullable(),
  para_to: z.number().nullable(),
  effective_from: z.string().nullable(),
  effective_to: z.string().nullable(),
  decision_date: z.string().nullable(),
  text: z.string(),
  score: z.number(),
  match_sources: z.array(z.string()),
  source_url: z.string().nullable(),
  status: z.string(),
  citation_label: z.string().nullable(),
});

export const LegalSearchResponseSchema = z.object({
  analysis: QueryAnalysisSchema,
  hits: z.array(RetrievalHitSchema),
  warnings: z.array(z.string()),
});

export const ReindexResponseSchema = z.object({
  document_id: z.string(),
  chunks_indexed: z.number(),
  status: z.string(),
});

export const BenchmarkCaseResultSchema = z.object({
  case_id: z.string(),
  category: z.string(),
  query: z.string(),
  passed: z.boolean(),
  rank_of_first_match: z.number().nullable(),
  failure_type: z.string().nullable(),
  top_hit_title: z.string().nullable(),
  top_hit_authority: z.string().nullable(),
  top_hit_score: z.number().nullable(),
});

export const BenchmarkReportSchema = z.object({
  total_cases: z.number(),
  passed_cases: z.number(),
  recall_at_10: z.number(),
  mrr: z.number(),
  primary_authority_top1_rate: z.number(),
  failures_by_type: z.record(z.string(), z.number()),
  results: z.array(BenchmarkCaseResultSchema),
});

export const VerifiedCitationSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  title: z.string(),
  source_type: z.string(),
  authority_level: z.string(),
  heading_path: z.string(),
  citation_label: z.string().nullable(),
  quoted_text: z.string(),
  quote_verified: z.boolean(),
  para_from: z.number().nullable(),
  para_to: z.number().nullable(),
  page_from: z.number().nullable(),
  page_to: z.number().nullable(),
  source_url: z.string().nullable(),
});

export const StructuredLegalAnswerSchema = z.object({
  abstained: z.boolean(),
  direct_answer: z.string(),
  applicable_provisions: z.string(),
  relevant_judgments: z.string(),
  current_legal_position: z.string(),
  secondary_commentary: z.string(),
  limitations: z.string(),
  rejected_citations_count: z.number(),
  unverified_quotes_stripped: z.number(),
});

export const AskResponseSchema = z.object({
  session_id: z.string(),
  message_id: z.string(),
  analysis: QueryAnalysisSchema,
  answer: StructuredLegalAnswerSchema,
  citations: z.array(VerifiedCitationSchema),
  verification_status: z.string(),
  warnings: z.array(z.string()),
  prompt_version: z.string(),
  model_name: z.string(),
});

export const ChatSessionSummarySchema = z.object({
  id: z.string(),
  owner_id: z.string(),
  case_id: z.string().nullable(),
  title: z.string(),
  as_of_date: z.string().nullable(),
  language: z.string(),
  prompt_version: z.string(),
  model_name: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const PaginatedChatSessionsSchema = z.object({
  items: z.array(ChatSessionSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const WorkflowBriefEnvelopeSchema = z.object({
  __kind: z.literal("workflow_brief"),
  user_prompt: z.string().optional(),
  attached_filename: z.string().nullable().optional(),
  workflow: z.record(z.unknown()),
});

export const ChatMessageSchema = z.object({
  id: z.string(),
  session_id: z.string(),
  role: z.string(),
  content: z.string(),
  structured_answer_json: z
    .union([StructuredLegalAnswerSchema, WorkflowBriefEnvelopeSchema])
    .nullable(),
  citations_json: z.array(VerifiedCitationSchema).nullable(),
  warnings_json: z.array(z.string()).nullable(),
  verification_status: z.string(),
  prompt_version: z.string().nullable(),
  model_name: z.string().nullable(),
  created_at: z.string(),
});

export const ChatSessionDetailSchema = z.object({
  session: ChatSessionSummarySchema,
  messages: z.array(ChatMessageSchema),
});

export const BookLicenceSchema = z.object({
  id: z.string(),
  edition_id: z.string(),
  licence_type: z.string(),
  holder_name: z.string(),
  permission_document_key: z.string().nullable(),
  permission_note: z.string().nullable(),
  redistributable: z.boolean(),
  approved_for_ingestion: z.boolean(),
  verified_at: z.string().nullable(),
  valid_until: z.string().nullable(),
});

export const BookChapterSchema = z.object({
  id: z.string(),
  edition_id: z.string(),
  chapter_number: z.number(),
  chapter_title: z.string(),
  section_heading: z.string().nullable(),
  page_from: z.number().nullable(),
  page_to: z.number().nullable(),
  text: z.string(),
});

export const BookEditionSummarySchema = z.object({
  id: z.string(),
  book_id: z.string(),
  document_id: z.string().nullable(),
  edition_label: z.string(),
  publication_year: z.number(),
  publication_date: z.string().nullable(),
  last_verified_date: z.string().nullable(),
  isbn: z.string().nullable(),
  is_current_edition: z.boolean(),
  ingest_status: z.string(),
  licences: z.array(BookLicenceSchema),
  chapters_count: z.number(),
});

export const BookSummarySchema = z.object({
  id: z.string(),
  title: z.string(),
  authors: z.array(z.string()),
  publisher: z.string().nullable(),
  isbn: z.string().nullable(),
  subject_category: z.string(),
  language: z.string(),
  source_type: z.string(),
  authority_level: z.string(),
  description: z.string().nullable(),
  status: z.string(),
  editions: z.array(BookEditionSummarySchema),
  created_at: z.string(),
  updated_at: z.string(),
});

export const PaginatedBooksSchema = z.object({
  items: z.array(BookSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const BookDetailSchema = z.object({
  book: BookSummarySchema,
  published_chapters: z.array(BookChapterSchema),
});

export const CreateBookResponseSchema = z.object({
  book: BookSummarySchema,
  edition: BookEditionSummarySchema,
});

export const BookPublishResponseSchema = z.object({
  edition: BookEditionSummarySchema,
  chunks_indexed: z.number(),
});

export const AcademicPublicationSchema = z.object({
  id: z.string(),
  document_id: z.string().nullable(),
  title: z.string(),
  authors: z.array(z.string()),
  journal_or_venue: z.string(),
  publication_year: z.number(),
  doi_or_identifier: z.string().nullable(),
  subject_category: z.string(),
  licence_type: z.string(),
  permission_document_key: z.string().nullable(),
  approved_for_ingestion: z.boolean(),
  authority_level: z.string(),
  status: z.string(),
  created_at: z.string(),
});

export const PaginatedAcademicSchema = z.object({
  items: z.array(AcademicPublicationSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const CasePartySchema = z.object({
  id: z.string(),
  name: z.string(),
  role: z.string(),
  notes: z.string().nullable(),
});

export const CaseDocumentSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  case_doc_type: z.string(),
  title: z.string(),
  original_filename: z.string(),
  mime_type: z.string(),
  file_size_bytes: z.number(),
  page_count: z.number().nullable(),
  ocr_used: z.boolean(),
  ocr_confidence: z.number().nullable(),
  extraction_warnings: z.array(z.string()).nullable(),
  document_date: z.string().nullable(),
  source_label: z.string().nullable(),
  created_at: z.string(),
});

export const CaseFactSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  source_document_id: z.string().nullable(),
  page_number: z.number().nullable(),
  fact_category: z.string(),
  fact_text: z.string(),
  source_quote: z.string().nullable(),
  verified_by_user: z.boolean(),
  user_note: z.string().nullable(),
});

export const CaseIssueSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  source_document_id: z.string().nullable(),
  issue_type: z.string(),
  title: z.string(),
  description: z.string(),
  applicable_provisions: z.array(z.string()).nullable(),
  missing_facts: z.array(z.string()).nullable(),
  severity: z.string(),
});

export const CaseEventSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  source_document_id: z.string().nullable(),
  page_number: z.number().nullable(),
  event_date: z.string().nullable(),
  date_label: z.string(),
  event_type: z.string(),
  title: z.string(),
  description: z.string(),
  verification_status: z.string(),
});

export const CaseEvidenceSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  case_document_id: z.string().nullable(),
  title: z.string(),
  evidence_type: z.string(),
  document_date: z.string().nullable(),
  source_party: z.string().nullable(),
  relevant_pages: z.string().nullable(),
  legal_issue_supported: z.string().nullable(),
  evidence_status: z.string(),
  notes: z.string().nullable(),
});

export const CaseAnalysisSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  status: z.string(),
  criminal_regime: z.string().nullable(),
  applicable_codes_json: z.array(z.string()).nullable(),
  claims_json: z.array(z.string()).nullable(),
  defences_json: z.array(z.string()).nullable(),
  relief_requested_json: z.array(z.string()).nullable(),
  missing_information_json: z.array(z.string()).nullable(),
  summary_text: z.string(),
  analysis_warnings_json: z.array(z.string()).nullable(),
  created_at: z.string(),
});

export const CaseSummarySchema = z.object({
  id: z.string(),
  owner_id: z.string(),
  title: z.string(),
  category: z.string(),
  user_role: z.string(),
  court_name: z.string().nullable(),
  state: z.string().nullable(),
  case_number: z.string().nullable(),
  current_stage: z.string().nullable(),
  incident_date: z.string().nullable(),
  filing_date: z.string().nullable(),
  summary: z.string().nullable(),
  relief_sought: z.string().nullable(),
  status: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const PaginatedCasesSchema = z.object({
  items: z.array(CaseSummarySchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});

export const CaseDetailSchema = z.object({
  case: CaseSummarySchema,
  parties: z.array(CasePartySchema),
  documents: z.array(CaseDocumentSchema),
  facts: z.array(CaseFactSchema),
  issues: z.array(CaseIssueSchema),
  events: z.array(CaseEventSchema),
  evidence: z.array(CaseEvidenceSchema),
  latest_analysis: CaseAnalysisSchema.nullable(),
});

export const SimilarCaseItemSchema = z.object({
  id: z.string(),
  judgment_id: z.string(),
  case_title: z.string(),
  neutral_citation: z.string().nullable(),
  decision_date: z.string().nullable(),
  disposal: z.string().nullable(),
  outcome_bucket: z.string(),
  similarity_score: z.number(),
  similarities: z.array(z.string()),
  differences: z.array(z.string()),
  arguments_accepted: z.array(z.string()),
  arguments_rejected: z.array(z.string()),
  relevant_paragraphs: z.array(z.number()),
  subsequent_treatment_summary: z.string().nullable(),
});

export const SimilarCasesReportSchema = z.object({
  case_id: z.string(),
  favourable: z.array(SimilarCaseItemSchema),
  unfavourable: z.array(SimilarCaseItemSchema),
  mixed: z.array(SimilarCaseItemSchema),
  disclaimer: z.string(),
});

export const StrategyOptionSchema = z.object({
  key: z.string(),
  title: z.string(),
  legal_basis: z.string(),
  supporting_judgments: z.array(z.string()),
  adverse_judgments: z.array(z.string()),
  evidence_required: z.array(z.string()),
  potential_objections: z.array(z.string()),
  procedural_requirements: z.array(z.string()),
  risks: z.array(z.string()),
  missing_information: z.array(z.string()),
  advocate_questions: z.array(z.string()),
});

export const CaseStrategyReportSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  qualitative_strength: z.string(),
  strength_factors: z.record(z.string(), z.unknown()),
  strategies: z.array(StrategyOptionSchema),
  safety_notice: z.string(),
  created_at: z.string(),
});

export const CaseExposureReportSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  applicable_date: z.string().nullable(),
  criminal_regime: z.string().nullable(),
  statutory_exposures: z.array(z.record(z.string(), z.unknown())),
  minimum_exposure_summary: z.string(),
  historical_outcomes_summary: z.string(),
  maximum_exposure_summary: z.string(),
  civil_exposure: z.record(z.string(), z.unknown()).nullable(),
  remedies: z.array(z.record(z.string(), z.unknown())),
  calculation_notes: z.array(z.string()),
  created_at: z.string(),
});

export const ReportTypeSchema = z.enum([
  "complete_case_analysis",
  "similar_judgment_research",
  "risk_and_penalty",
  "legal_strategy",
  "evidence_gap",
  "advocate_preparation",
  "complete_litigation_intelligence",
]);

export const CaseReportSchema = z.object({
  id: z.string(),
  case_id: z.string(),
  report_type: z.string(),
  title: z.string(),
  language: z.string(),
  status: z.string(),
  sha256: z.string().nullable(),
  file_size_bytes: z.number().nullable(),
  page_count: z.number().nullable(),
  error_message: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const DpdpPrivacySummarySchema = z.object({
  user_id: z.string(),
  email: z.string(),
  online_notice_accepted_at: z.string().nullable(),
  cases_count: z.number(),
  case_documents_count: z.number(),
  case_reports_count: z.number(),
  chat_sessions_count: z.number(),
  chat_messages_count: z.number(),
  audit_events_count: z.number(),
  retention_policy_summary: z.string(),
});

export const DpdpExportSchema = z.object({
  exported_at: z.string(),
  schema_version: z.string(),
  account: UserPublicSchema,
  online_notice_accepted_at: z.string().nullable(),
  privacy_summary: DpdpPrivacySummarySchema,
  cases: z.array(z.record(z.string(), z.unknown())),
  chat_sessions: z.array(z.record(z.string(), z.unknown())),
  disclosures: z.array(z.string()),
});

export const UpdateRunSchema = z.object({
  id: z.string(),
  source_id: z.string(),
  triggered_by_id: z.string().nullable(),
  trigger_mode: z.string(),
  status: z.string(),
  discovered_count: z.number(),
  staged_count: z.number(),
  skipped_count: z.number(),
  failed_count: z.number(),
  summary_json: z.record(z.string(), z.unknown()).nullable(),
  error_message: z.string().nullable(),
  started_at: z.string(),
  completed_at: z.string().nullable(),
});

export const DataPackageSchema = z.object({
  id: z.string(),
  package_id: z.string(),
  version: z.string(),
  edition_compatibility: z.string(),
  status: z.string(),
  document_count: z.number(),
  chunk_count: z.number(),
  bundle_size_bytes: z.number(),
  bundle_sha256: z.string(),
  manifest_sha256: z.string(),
  signature_algorithm: z.string(),
  signature_b64: z.string(),
  public_key_b64: z.string(),
  published_at: z.string().nullable(),
  revoked_reason: z.string().nullable(),
  created_at: z.string(),
});

export const PackageVerificationSchema = z.object({
  package_id: z.string(),
  valid: z.boolean(),
  signature_valid: z.boolean(),
  manifest_hash_valid: z.boolean(),
  bundle_hash_valid: z.boolean(),
  chunks_hash_valid: z.boolean(),
  verified_documents: z.number(),
  errors: z.array(z.string()),
});

export const ModelCatalogueSchema = z.object({
  id: z.string(),
  name: z.string(),
  role: z.string(),
  provider: z.string(),
  model_format: z.string(),
  version_tag: z.string(),
  sha256_digest: z.string().nullable(),
  licence: z.string(),
  commercial_use_allowed: z.boolean(),
  context_length: z.number().nullable(),
  supports_hindi: z.boolean(),
  offline_compatible: z.boolean(),
  is_active: z.boolean(),
  download_source_url: z.string().nullable(),
  notes: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const OfflineStatusSchema = z.object({
  app_mode: z.string(),
  offline_ready: z.boolean(),
  database_backend: z.string(),
  storage_backend: z.string(),
  vector_backend: z.string(),
  offline_data_dir: z.string(),
  llm_provider: z.string(),
  llm_base_url: z.string(),
  ollama_reachable: z.boolean(),
  ollama_models: z.array(z.string()),
  published_documents_count: z.number(),
  tauri_scaffold_present: z.boolean(),
  desktop_binary_note: z.string(),
});

export const OfflineImportResponseSchema = z.object({
  package_id: z.string(),
  imported_documents: z.number(),
  skipped_documents: z.number(),
  imported_chunks: z.number(),
  verified_documents: z.number(),
});

export const ErrorEnvelopeSchema = z.object({
  code: z.string(),
  message: z.string(),
  request_id: z.string(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;
export type ReadinessResponse = z.infer<typeof ReadinessResponseSchema>;
export type SystemStatusResponse = z.infer<typeof SystemStatusResponseSchema>;
export type UserRole = z.infer<typeof UserRoleSchema>;
export type UserStatus = z.infer<typeof UserStatusSchema>;
export type UserPublic = z.infer<typeof UserPublicSchema>;
export type AuthSessionResponse = z.infer<typeof AuthSessionResponseSchema>;
export type SignupResponse = z.infer<typeof SignupResponseSchema>;
export type MessageResponse = z.infer<typeof MessageResponseSchema>;
export type MFASetupResponse = z.infer<typeof MFASetupResponseSchema>;
export type AdminOverviewResponse = z.infer<typeof AdminOverviewSchema>;
export type PaginatedUsersResponse = z.infer<typeof PaginatedUsersSchema>;
export type PaginatedAuditLogsResponse = z.infer<typeof PaginatedAuditLogsSchema>;
export type SourceKind = z.infer<typeof SourceKindSchema>;
export type DocumentType = z.infer<typeof DocumentTypeSchema>;
export type DocumentStatus = z.infer<typeof DocumentStatusSchema>;
export type SourceItem = z.infer<typeof SourceSchema>;
export type PaginatedSourcesResponse = z.infer<typeof PaginatedSourcesSchema>;
export type PaginatedJobsResponse = z.infer<typeof PaginatedJobsSchema>;
export type DocumentSummary = z.infer<typeof DocumentSummarySchema>;
export type DocumentDetail = z.infer<typeof DocumentDetailSchema>;
export type PaginatedDocumentsResponse = z.infer<typeof PaginatedDocumentsSchema>;
export type DocumentUploadResponse = z.infer<typeof DocumentUploadResponseSchema>;
export type ActKind = z.infer<typeof ActKindSchema>;
export type JurisdictionLevel = z.infer<typeof JurisdictionLevelSchema>;
export type ActSummary = z.infer<typeof ActSummarySchema>;
export type PaginatedActsResponse = z.infer<typeof PaginatedActsSchema>;
export type ActDetailResponse = z.infer<typeof ActDetailSchema>;
export type ConstitutionArticleDetailResponse = z.infer<typeof ConstitutionArticleDetailSchema>;
export type ProvisionComparisonResponse = z.infer<typeof ProvisionComparisonSchema>;
export type CriminalCodeCheckResponse = z.infer<typeof CriminalCodeCheckSchema>;
export type ParseDocumentToActResponse = z.infer<typeof ParseDocumentToActResponseSchema>;
export type CourtLevel = z.infer<typeof CourtLevelSchema>;
export type JudgmentRecordType = z.infer<typeof JudgmentRecordTypeSchema>;
export type TreatmentRelation = z.infer<typeof TreatmentRelationSchema>;
export type CourtItem = z.infer<typeof CourtSchema>;
export type JudgmentSummary = z.infer<typeof JudgmentSummarySchema>;
export type JudgmentDetail = z.infer<typeof JudgmentDetailSchema>;
export type PaginatedJudgmentsResponse = z.infer<typeof PaginatedJudgmentsSchema>;
export type SimilarJudgmentsResponse = z.infer<typeof SimilarJudgmentsSchema>;
export type BatchImportResponse = z.infer<typeof BatchImportResponseSchema>;
export type QueryAnalysis = z.infer<typeof QueryAnalysisSchema>;
export type RetrievalHit = z.infer<typeof RetrievalHitSchema>;
export type LegalSearchResponse = z.infer<typeof LegalSearchResponseSchema>;
export type ReindexResponse = z.infer<typeof ReindexResponseSchema>;
export type BenchmarkCaseResult = z.infer<typeof BenchmarkCaseResultSchema>;
export type BenchmarkReportResponse = z.infer<typeof BenchmarkReportSchema>;
export type VerifiedCitation = z.infer<typeof VerifiedCitationSchema>;
export type StructuredLegalAnswer = z.infer<typeof StructuredLegalAnswerSchema>;
export type AskResponse = z.infer<typeof AskResponseSchema>;
export type ChatSessionSummary = z.infer<typeof ChatSessionSummarySchema>;
export type PaginatedChatSessionsResponse = z.infer<typeof PaginatedChatSessionsSchema>;
export type ChatMessageItem = z.infer<typeof ChatMessageSchema>;
export type ChatSessionDetailResponse = z.infer<typeof ChatSessionDetailSchema>;
export type BookLicence = z.infer<typeof BookLicenceSchema>;
export type BookChapter = z.infer<typeof BookChapterSchema>;
export type BookEditionSummary = z.infer<typeof BookEditionSummarySchema>;
export type BookSummary = z.infer<typeof BookSummarySchema>;
export type PaginatedBooksResponse = z.infer<typeof PaginatedBooksSchema>;
export type BookDetailResponse = z.infer<typeof BookDetailSchema>;
export type BookPublishResponse = z.infer<typeof BookPublishResponseSchema>;
export type AcademicPublicationItem = z.infer<typeof AcademicPublicationSchema>;
export type PaginatedAcademicResponse = z.infer<typeof PaginatedAcademicSchema>;
export type CaseDocumentItem = z.infer<typeof CaseDocumentSchema>;
export type CaseFactItem = z.infer<typeof CaseFactSchema>;
export type CaseIssueItem = z.infer<typeof CaseIssueSchema>;
export type CaseEventItem = z.infer<typeof CaseEventSchema>;
export type CaseEvidenceItem = z.infer<typeof CaseEvidenceSchema>;
export type CaseAnalysisItem = z.infer<typeof CaseAnalysisSchema>;
export type CaseSummary = z.infer<typeof CaseSummarySchema>;
export type PaginatedCasesResponse = z.infer<typeof PaginatedCasesSchema>;
export type CaseDetailResponse = z.infer<typeof CaseDetailSchema>;
export type SimilarCaseItem = z.infer<typeof SimilarCaseItemSchema>;
export type SimilarCasesReportResponse = z.infer<typeof SimilarCasesReportSchema>;
export type StrategyOption = z.infer<typeof StrategyOptionSchema>;
export type CaseStrategyReportResponse = z.infer<typeof CaseStrategyReportSchema>;
export type CaseExposureReportResponse = z.infer<typeof CaseExposureReportSchema>;
export type ReportType = z.infer<typeof ReportTypeSchema>;
export type CaseReportItem = z.infer<typeof CaseReportSchema>;
export type DpdpPrivacySummaryResponse = z.infer<typeof DpdpPrivacySummarySchema>;
export type DpdpExportResponse = z.infer<typeof DpdpExportSchema>;
export type UpdateRunItem = z.infer<typeof UpdateRunSchema>;
export type DataPackageItem = z.infer<typeof DataPackageSchema>;
export type PackageVerificationResult = z.infer<typeof PackageVerificationSchema>;
export type ModelCatalogueItem = z.infer<typeof ModelCatalogueSchema>;
export type OfflineStatusResponse = z.infer<typeof OfflineStatusSchema>;
export type OfflineImportResponse = z.infer<typeof OfflineImportResponseSchema>;

let inMemoryCsrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const match = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("bharatlaw_csrf="));
  if (!match) {
    return null;
  }
  return decodeURIComponent(match.split("=").slice(1).join("="));
}

export class ApiClientError extends Error {
  readonly statusCode: number;
  readonly code: string;
  readonly requestId: string;

  constructor(
    message: string,
    statusCode: number,
    code = "api_error",
    requestId = "unknown"
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.code = code;
    this.requestId = requestId;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  allowDegradedStatus?: boolean;
}

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestOptions = {}
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  if (method !== "GET") {
    const csrf = readCsrfCookie() ?? inMemoryCsrfToken;
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const bodyPayload =
    options.body === undefined
      ? undefined
      : options.body instanceof FormData
        ? options.body
        : JSON.stringify(options.body);

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers,
    body: bodyPayload,
  });

  if (!response.ok && !(options.allowDegradedStatus && response.status === 503)) {
    let errorMessage = `Request failed (${response.status})`;
    let errorCode = `http_${response.status}`;
    let requestId = response.headers.get("X-Request-ID") ?? "unknown";
    try {
      const errRaw: unknown = await response.json();
      const parsed = ErrorEnvelopeSchema.safeParse(errRaw);
      if (parsed.success) {
        errorMessage = parsed.data.message;
        errorCode = parsed.data.code;
        requestId = parsed.data.request_id;
      }
    } catch {
      // Fall back to HTTP status message if response body is not JSON
    }
    throw new ApiClientError(errorMessage, response.status, errorCode, requestId);
  }

  const raw: unknown = await response.json();
  return schema.parse(raw);
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson("/health", HealthResponseSchema);
}

export function fetchReadiness(): Promise<ReadinessResponse> {
  return requestJson("/ready", ReadinessResponseSchema, { allowDegradedStatus: true });
}

export function fetchSystemStatus(): Promise<SystemStatusResponse> {
  return requestJson("/system/status", SystemStatusResponseSchema);
}

export function signupAccount(payload: {
  email: string;
  full_name: string;
  password: string;
  role: "user" | "advocate";
  accepted_online_notice: boolean;
}): Promise<SignupResponse> {
  return requestJson("/auth/signup", SignupResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function verifyEmailToken(token: string): Promise<MessageResponse> {
  return requestJson("/auth/verify-email", MessageResponseSchema, {
    method: "POST",
    body: { token },
  });
}

export function resendVerificationEmail(email: string): Promise<MessageResponse> {
  return requestJson("/auth/resend-verification", MessageResponseSchema, {
    method: "POST",
    body: { email },
  });
}

export async function loginAccount(payload: {
  email: string;
  password: string;
  totp_code?: string;
}): Promise<AuthSessionResponse> {
  const data = await requestJson("/auth/login", AuthSessionResponseSchema, {
    method: "POST",
    body: payload,
  });
  setCsrfToken(data.csrf_token);
  return data;
}

export async function fetchCurrentSession(): Promise<AuthSessionResponse> {
  const data = await requestJson("/auth/me", AuthSessionResponseSchema);
  setCsrfToken(data.csrf_token);
  return data;
}

export async function logoutAccount(): Promise<MessageResponse> {
  const data = await requestJson("/auth/logout", MessageResponseSchema, {
    method: "POST",
  });
  setCsrfToken(null);
  return data;
}

export function forgotPasswordRequest(email: string): Promise<MessageResponse> {
  return requestJson("/auth/forgot-password", MessageResponseSchema, {
    method: "POST",
    body: { email },
  });
}

export function resetPasswordConfirm(payload: {
  token: string;
  new_password: string;
}): Promise<MessageResponse> {
  return requestJson("/auth/reset-password", MessageResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function setupMfa(): Promise<MFASetupResponse> {
  return requestJson("/auth/mfa/setup", MFASetupResponseSchema, { method: "POST" });
}

export function verifyMfa(code: string): Promise<MessageResponse> {
  return requestJson("/auth/mfa/verify", MessageResponseSchema, {
    method: "POST",
    body: { code },
  });
}

export function fetchAdminOverview(): Promise<AdminOverviewResponse> {
  return requestJson("/admin/overview", AdminOverviewSchema);
}

export function fetchAdminUsers(page = 1, pageSize = 20): Promise<PaginatedUsersResponse> {
  return requestJson(`/admin/users?page=${page}&page_size=${pageSize}`, PaginatedUsersSchema);
}

export function updateAdminUser(
  userId: string,
  payload: { role?: UserRole; status?: UserStatus; reason: string }
): Promise<UserPublic> {
  return requestJson(`/admin/users/${userId}/role`, UserPublicSchema, {
    method: "PATCH",
    body: payload,
  });
}

export function fetchAdminAuditLogs(
  page = 1,
  pageSize = 25
): Promise<PaginatedAuditLogsResponse> {
  return requestJson(
    `/admin/audit-logs?page=${page}&page_size=${pageSize}`,
    PaginatedAuditLogsSchema
  );
}

export function fetchAdminSources(page = 1, pageSize = 50): Promise<PaginatedSourcesResponse> {
  return requestJson(`/admin/sources?page=${page}&page_size=${pageSize}`, PaginatedSourcesSchema);
}

export function createAdminSource(payload: {
  name: string;
  source_kind: SourceKind;
  base_url: string;
  licence: string;
  terms_note?: string;
  requires_permission_record: boolean;
}): Promise<SourceItem> {
  return requestJson("/admin/sources", SourceSchema, {
    method: "POST",
    body: payload,
  });
}

export function uploadAdminDocument(formData: FormData): Promise<DocumentUploadResponse> {
  return requestJson("/admin/ingestion/upload", DocumentUploadResponseSchema, {
    method: "POST",
    body: formData,
  });
}

export function fetchIngestionJobs(page = 1, pageSize = 25): Promise<PaginatedJobsResponse> {
  return requestJson(
    `/admin/ingestion/jobs?page=${page}&page_size=${pageSize}`,
    PaginatedJobsSchema
  );
}

export function fetchReviewQueue(
  statusFilter = "pending",
  page = 1,
  pageSize = 25
): Promise<PaginatedDocumentsResponse> {
  return requestJson(
    `/admin/review-queue?status=${encodeURIComponent(statusFilter)}&page=${page}&page_size=${pageSize}`,
    PaginatedDocumentsSchema
  );
}

export function fetchDocumentDetail(documentId: string): Promise<DocumentDetail> {
  return requestJson(`/admin/documents/${documentId}`, DocumentDetailSchema);
}

export function getDocumentOriginalUrl(documentId: string): string {
  return `${API_BASE}/admin/documents/${documentId}/original`;
}

export function approveReviewDocument(
  documentId: string,
  payload: {
    publish_immediately: boolean;
    title?: string;
    language?: string;
    extracted_text?: string;
    notes?: string;
  }
): Promise<DocumentSummary> {
  return requestJson(`/admin/review/${documentId}/approve`, DocumentSummarySchema, {
    method: "POST",
    body: payload,
  });
}

export function rejectReviewDocument(
  documentId: string,
  notes: string
): Promise<DocumentSummary> {
  return requestJson(`/admin/review/${documentId}/reject`, DocumentSummarySchema, {
    method: "POST",
    body: { notes },
  });
}

export function withdrawDocument(documentId: string, notes: string): Promise<DocumentSummary> {
  return requestJson(`/admin/documents/${documentId}/withdraw`, DocumentSummarySchema, {
    method: "POST",
    body: { notes },
  });
}

export function searchApprovedDocuments(params: {
  q?: string;
  doc_type?: DocumentType | "";
  page?: number;
}): Promise<PaginatedDocumentsResponse> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) {
    qs.set("q", params.q.trim());
  }
  if (params.doc_type) {
    qs.set("doc_type", params.doc_type);
  }
  qs.set("page", String(params.page ?? 1));
  return requestJson(`/legal/documents?${qs.toString()}`, PaginatedDocumentsSchema);
}

export function fetchConstitution(params?: {
  as_of?: string;
  q?: string;
}): Promise<ActDetailResponse> {
  const qs = new URLSearchParams();
  if (params?.as_of) {
    qs.set("as_of", params.as_of);
  }
  if (params?.q?.trim()) {
    qs.set("q", params.q.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/constitution${suffix}`, ActDetailSchema);
}

export function fetchConstitutionArticle(
  articleNumber: string,
  asOf?: string
): Promise<ConstitutionArticleDetailResponse> {
  const suffix = asOf ? `?as_of=${encodeURIComponent(asOf)}` : "";
  return requestJson(
    `/constitution/${encodeURIComponent(articleNumber)}${suffix}`,
    ConstitutionArticleDetailSchema
  );
}

export function fetchLegislation(params?: {
  kind?: ActKind | "";
  jurisdiction?: JurisdictionLevel | "";
  state?: string;
  q?: string;
  page?: number;
}): Promise<PaginatedActsResponse> {
  const qs = new URLSearchParams();
  if (params?.kind) {
    qs.set("kind", params.kind);
  }
  if (params?.jurisdiction) {
    qs.set("jurisdiction", params.jurisdiction);
  }
  if (params?.state?.trim()) {
    qs.set("state", params.state.trim());
  }
  if (params?.q?.trim()) {
    qs.set("q", params.q.trim());
  }
  qs.set("page", String(params?.page ?? 1));
  return requestJson(`/legislation?${qs.toString()}`, PaginatedActsSchema);
}

export function fetchLegislationDetail(params: {
  actId: string;
  as_of?: string;
  q?: string;
}): Promise<ActDetailResponse> {
  const qs = new URLSearchParams();
  if (params.as_of) {
    qs.set("as_of", params.as_of);
  }
  if (params.q?.trim()) {
    qs.set("q", params.q.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/legislation/${params.actId}${suffix}`, ActDetailSchema);
}

export function compareProvisionAcrossDates(params: {
  actId: string;
  provisionId: string;
  fromDate: string;
  toDate: string;
}): Promise<ProvisionComparisonResponse> {
  const qs = new URLSearchParams({
    from_date: params.fromDate,
    to_date: params.toDate,
  });
  return requestJson(
    `/legislation/${params.actId}/provisions/${params.provisionId}/compare?${qs.toString()}`,
    ProvisionComparisonSchema
  );
}

export function checkCriminalCodeRegime(
  eventDate?: string
): Promise<CriminalCodeCheckResponse> {
  const suffix = eventDate ? `?event_date=${encodeURIComponent(eventDate)}` : "";
  return requestJson(`/legal/criminal-code-check${suffix}`, CriminalCodeCheckSchema);
}

export function adminCreateAct(payload: {
  short_title: string;
  act_number?: string;
  year: number;
  kind: ActKind;
  jurisdiction: JurisdictionLevel;
  state?: string;
  enactment_date?: string;
  assent_date?: string;
  publication_date?: string;
  commencement_date?: string;
  repeal_date?: string;
  official_source_url?: string;
}): Promise<ActSummary> {
  return requestJson("/admin/legislation/acts", ActSummarySchema, {
    method: "POST",
    body: payload,
  });
}

export function adminParseDocumentToAct(
  documentId: string,
  payload: {
    short_title: string;
    act_number?: string;
    year: number;
    kind: ActKind;
    jurisdiction: JurisdictionLevel;
    state?: string;
    commencement_date?: string;
    official_source_url?: string;
    publish: boolean;
  }
): Promise<ParseDocumentToActResponse> {
  return requestJson(
    `/admin/legislation/parse-document/${documentId}`,
    ParseDocumentToActResponseSchema,
    { method: "POST", body: payload }
  );
}

export function adminAddProvisionVersion(
  provisionId: string,
  payload: {
    text: string;
    effective_from: string;
    effective_to?: string;
    change_note?: string;
  }
): Promise<z.infer<typeof ProvisionVersionSchema>> {
  return requestJson(
    `/admin/legislation/provisions/${provisionId}/versions`,
    ProvisionVersionSchema,
    { method: "POST", body: payload }
  );
}

export function fetchCourts(): Promise<CourtItem[]> {
  return requestJson("/courts", z.array(CourtSchema));
}

export function searchJudgments(payload: {
  q?: string;
  court_level?: CourtLevel | "";
  state?: string;
  date_from?: string;
  date_to?: string;
  judge?: string;
  case_number?: string;
  citation?: string;
  act?: string;
  section?: string;
  article?: string;
  disposal?: string;
  record_type?: JudgmentRecordType | "";
  page?: number;
  page_size?: number;
}): Promise<PaginatedJudgmentsResponse> {
  const cleaned: Record<string, unknown> = {
    page: payload.page ?? 1,
    page_size: payload.page_size ?? 20,
  };
  for (const [k, v] of Object.entries(payload)) {
    if (k !== "page" && k !== "page_size" && v !== undefined && v !== "") {
      cleaned[k] = v;
    }
  }
  return requestJson("/judgments/search", PaginatedJudgmentsSchema, {
    method: "POST",
    body: cleaned,
  });
}

export function fetchJudgmentDetail(judgmentId: string): Promise<JudgmentDetail> {
  return requestJson(`/judgments/${judgmentId}`, JudgmentDetailSchema);
}

export function getJudgmentPdfUrl(judgmentId: string): string {
  return `${API_BASE}/judgments/${judgmentId}/pdf`;
}

export function fetchSimilarJudgments(payload: {
  judgment_id?: string;
  query_text?: string;
  limit?: number;
}): Promise<SimilarJudgmentsResponse> {
  return requestJson("/judgments/similar", SimilarJudgmentsSchema, {
    method: "POST",
    body: payload,
  });
}

export function adminCreateCourt(payload: {
  name: string;
  short_code: string;
  level: CourtLevel;
  state?: string;
  official_url?: string;
  binding_scope: string;
}): Promise<CourtItem> {
  return requestJson("/admin/courts", CourtSchema, {
    method: "POST",
    body: payload,
  });
}

export function adminRegisterJudgment(payload: {
  document_id: string;
  court_id: string;
  record_type: JudgmentRecordType;
  case_title: string;
  case_number: string;
  neutral_citation?: string;
  reported_citation?: string;
  bench?: string;
  judges?: string[];
  decision_date?: string;
  disposal?: string;
  attribution?: string;
}): Promise<JudgmentSummary> {
  return requestJson("/admin/judgments", JudgmentSummarySchema, {
    method: "POST",
    body: payload,
  });
}

export function adminAddTreatment(
  judgmentId: string,
  payload: {
    earlier_judgment_id: string;
    relation: TreatmentRelation;
    evidence_para: number;
    evidence_quote?: string;
  }
): Promise<z.infer<typeof TreatmentSchema>> {
  return requestJson(`/admin/judgments/${judgmentId}/treatments`, TreatmentSchema, {
    method: "POST",
    body: payload,
  });
}

export function adminImportJudgmentsBatch(payload: {
  feed_type: "aws_sc" | "local_dir";
  local_directory?: string;
  year_filter?: number;
  limit: number;
  resume: boolean;
  publish_verified: boolean;
}): Promise<BatchImportResponse> {
  return requestJson("/admin/judgments/import-batch", BatchImportResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function searchLegalHybrid(payload: {
  query: string;
  as_of_date?: string;
  source_type?: string;
  authority_level?: string;
  court_level?: string;
  state?: string;
  top_k?: number;
}): Promise<LegalSearchResponse> {
  const cleaned: Record<string, unknown> = { query: payload.query };
  if (payload.as_of_date) cleaned.as_of_date = payload.as_of_date;
  if (payload.source_type) cleaned.source_type = payload.source_type;
  if (payload.authority_level) cleaned.authority_level = payload.authority_level;
  if (payload.court_level) cleaned.court_level = payload.court_level;
  if (payload.state) cleaned.state = payload.state;
  if (payload.top_k !== undefined) cleaned.top_k = payload.top_k;
  return requestJson("/legal/search", LegalSearchResponseSchema, {
    method: "POST",
    body: cleaned,
  });
}

export function adminReindexDocument(documentId: string): Promise<ReindexResponse> {
  return requestJson(`/admin/documents/${documentId}/reindex`, ReindexResponseSchema, {
    method: "POST",
  });
}

export function adminRunRetrievalBenchmark(
  payload: { top_k?: number } = {}
): Promise<BenchmarkReportResponse> {
  return requestJson("/admin/rag/benchmark", BenchmarkReportSchema, {
    method: "POST",
    body: payload,
  });
}

export function askLegalQuestion(payload: {
  query: string;
  session_id?: string;
  as_of_date?: string;
  authority_level?: string;
  top_k?: number;
}): Promise<AskResponse> {
  const cleaned: Record<string, unknown> = { query: payload.query };
  if (payload.session_id) cleaned.session_id = payload.session_id;
  if (payload.as_of_date) cleaned.as_of_date = payload.as_of_date;
  if (payload.authority_level) cleaned.authority_level = payload.authority_level;
  if (payload.top_k !== undefined) cleaned.top_k = payload.top_k;
  return requestJson("/legal/ask", AskResponseSchema, {
    method: "POST",
    body: cleaned,
  });
}

export async function askLegalQuestionStream(
  payload: {
    query: string;
    session_id?: string;
    as_of_date?: string;
    authority_level?: string;
    top_k?: number;
  },
  callbacks: {
    onToken?: (token: string) => void;
    onVerified?: (res: AskResponse) => void;
  }
): Promise<AskResponse> {
  const cleaned: Record<string, unknown> = { query: payload.query };
  if (payload.session_id) cleaned.session_id = payload.session_id;
  if (payload.as_of_date) cleaned.as_of_date = payload.as_of_date;
  if (payload.authority_level) cleaned.authority_level = payload.authority_level;
  if (payload.top_k !== undefined) cleaned.top_k = payload.top_k;

  const headers: Record<string, string> = {
    Accept: "text/event-stream",
    "Content-Type": "application/json",
  };
  const csrf = readCsrfCookie() ?? inMemoryCsrfToken;
  if (csrf) {
    headers["X-CSRF-Token"] = csrf;
  }

  const response = await fetch(`${API_BASE}/legal/ask/stream`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(cleaned),
  });
  if (!response.ok || !response.body) {
    throw new ApiClientError(`Stream request failed (${response.status})`, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let verifiedResult: AskResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let eventName = "message";
      let dataLine = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine = line.slice(5).trim();
      }
      if (!dataLine) continue;
      const parsedJson: unknown = JSON.parse(dataLine);
      if (
        eventName === "token" &&
        typeof parsedJson === "object" &&
        parsedJson !== null &&
        "token" in parsedJson
      ) {
        const tok = (parsedJson as { token?: unknown }).token;
        if (typeof tok === "string") {
          callbacks.onToken?.(tok);
        }
      } else if (eventName === "verified") {
        verifiedResult = AskResponseSchema.parse(parsedJson);
        callbacks.onVerified?.(verifiedResult);
      } else if (eventName === "error") {
        const msg =
          typeof parsedJson === "object" &&
          parsedJson !== null &&
          "message" in parsedJson &&
          typeof (parsedJson as { message?: unknown }).message === "string"
            ? (parsedJson as { message: string }).message
            : "LLM inference stream error.";
        throw new ApiClientError(msg, 503, "llm_unavailable");
      }
    }
  }

  if (!verifiedResult) {
    throw new ApiClientError("Assistant stream completed without verified response.", 502);
  }
  return verifiedResult;
}

export function fetchChatSessions(page = 1, pageSize = 25): Promise<PaginatedChatSessionsResponse> {
  return requestJson(`/chat/sessions?page=${page}&page_size=${pageSize}`, PaginatedChatSessionsSchema);
}

export function fetchChatSessionDetail(sessionId: string): Promise<ChatSessionDetailResponse> {
  return requestJson(`/chat/sessions/${sessionId}`, ChatSessionDetailSchema);
}

export function fetchBooksCatalog(params: {
  subject_category?: string;
  query?: string;
  year?: number;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedBooksResponse> {
  const qs = new URLSearchParams();
  if (params.subject_category) qs.set("subject_category", params.subject_category);
  if (params.query) qs.set("query", params.query);
  if (params.year !== undefined) qs.set("year", String(params.year));
  if (params.page !== undefined) qs.set("page", String(params.page));
  if (params.page_size !== undefined) qs.set("page_size", String(params.page_size));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/books${suffix}`, PaginatedBooksSchema);
}

export function fetchBookDetail(bookId: string): Promise<BookDetailResponse> {
  return requestJson(`/books/${bookId}`, BookDetailSchema);
}

export function searchBooksLibrary(payload: {
  query: string;
  source_type?: string;
  top_k?: number;
}): Promise<LegalSearchResponse> {
  return requestJson("/books/search", LegalSearchResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function fetchAcademicPublications(
  subjectCategory?: string
): Promise<PaginatedAcademicResponse> {
  const qs = subjectCategory ? `?subject_category=${encodeURIComponent(subjectCategory)}` : "";
  return requestJson(`/academic-publications${qs}`, PaginatedAcademicSchema);
}

export function adminCreateBook(payload: {
  title: string;
  authors: string[];
  publisher?: string;
  isbn?: string;
  subject_category: string;
  language?: string;
  source_type?: string;
  description?: string;
  edition_label: string;
  publication_year: number;
  is_current_edition?: boolean;
}) {
  return requestJson("/admin/books", CreateBookResponseSchema, {
    method: "POST",
    body: payload,
  });
}

export function adminUploadEditionLicence(
  editionId: string,
  formData: FormData
): Promise<BookLicence> {
  return requestJson(`/admin/books/editions/${editionId}/licence`, BookLicenceSchema, {
    method: "POST",
    body: formData,
  });
}

export function adminIngestEditionContent(
  editionId: string,
  formData: FormData
): Promise<BookPublishResponse> {
  return requestJson(`/admin/books/editions/${editionId}/ingest`, BookPublishResponseSchema, {
    method: "POST",
    body: formData,
  });
}

export function adminPublishEdition(editionId: string): Promise<BookPublishResponse> {
  return requestJson(`/admin/books/editions/${editionId}/publish`, BookPublishResponseSchema, {
    method: "POST",
  });
}

export function adminCreateAcademicPublication(
  formData: FormData
): Promise<AcademicPublicationItem> {
  return requestJson("/admin/academic-publications", AcademicPublicationSchema, {
    method: "POST",
    body: formData,
  });
}

export function fetchMyCases(page = 1, pageSize = 20): Promise<PaginatedCasesResponse> {
  return requestJson(`/cases?page=${page}&page_size=${pageSize}`, PaginatedCasesSchema);
}

export function createPrivateCase(payload: {
  title: string;
  category: string;
  user_role: string;
  court_name?: string;
  state?: string;
  case_number?: string;
  current_stage?: string;
  incident_date?: string;
  summary?: string;
  relief_sought?: string;
  opposing_party?: string;
}): Promise<CaseDetailResponse> {
  return requestJson("/cases", CaseDetailSchema, {
    method: "POST",
    body: payload,
  });
}

export function fetchCaseDetail(caseId: string): Promise<CaseDetailResponse> {
  return requestJson(`/cases/${caseId}`, CaseDetailSchema);
}

export function uploadPrivateCaseDocument(
  caseId: string,
  formData: FormData
): Promise<CaseDocumentItem> {
  return requestJson(`/cases/${caseId}/documents`, CaseDocumentSchema, {
    method: "POST",
    body: formData,
  });
}

export function getPrivateCaseDocumentOriginalUrl(caseId: string, documentId: string): string {
  return `${API_BASE}/cases/${caseId}/documents/${documentId}/original`;
}

export function runPrivateCaseAnalysis(caseId: string): Promise<CaseDetailResponse> {
  return requestJson(`/cases/${caseId}/analyse`, CaseDetailSchema, {
    method: "POST",
  });
}

export function updatePrivateCaseFact(
  caseId: string,
  factId: string,
  payload: { fact_category?: string; fact_text?: string; verified_by_user?: boolean; user_note?: string }
): Promise<CaseFactItem> {
  return requestJson(`/cases/${caseId}/facts/${factId}`, CaseFactSchema, {
    method: "PATCH",
    body: payload,
  });
}

export function updatePrivateCaseEvent(
  caseId: string,
  eventId: string,
  payload: { verification_status?: string }
): Promise<CaseEventItem> {
  return requestJson(`/cases/${caseId}/events/${eventId}`, CaseEventSchema, {
    method: "PATCH",
    body: payload,
  });
}

export function deletePrivateCase(caseId: string): Promise<MessageResponse> {
  return requestJson(`/cases/${caseId}`, MessageResponseSchema, {
    method: "DELETE",
  });
}

export function fetchCaseSimilarCases(
  caseId: string,
  limit = 12
): Promise<SimilarCasesReportResponse> {
  return requestJson(`/cases/${caseId}/similar-cases`, SimilarCasesReportSchema, {
    method: "POST",
    body: { limit },
  });
}

export function fetchCaseStrategy(caseId: string): Promise<CaseStrategyReportResponse> {
  return requestJson(`/cases/${caseId}/strategy`, CaseStrategyReportSchema, {
    method: "POST",
  });
}

export function fetchCaseRiskAnalysis(
  caseId: string,
  payload: {
    claimed_principal_inr?: number;
    annual_interest_rate_pct?: number;
    duration_years?: number;
    contractual_penalty_cap_inr?: number;
    claimed_damages_inr?: number;
  } = {}
): Promise<CaseExposureReportResponse> {
  return requestJson(`/cases/${caseId}/risk-analysis`, CaseExposureReportSchema, {
    method: "POST",
    body: payload,
  });
}

export function generateCaseReport(
  caseId: string,
  payload: { report_type: ReportType; language?: string }
): Promise<CaseReportItem> {
  return requestJson(`/cases/${caseId}/reports`, CaseReportSchema, {
    method: "POST",
    body: payload,
  });
}

export function fetchCaseReports(caseId: string): Promise<CaseReportItem[]> {
  return requestJson(`/cases/${caseId}/reports`, z.array(CaseReportSchema));
}

export function getCaseReportDownloadUrl(caseId: string, reportId: string): string {
  return `${API_BASE}/cases/${caseId}/reports/${reportId}/download`;
}

export function fetchDpdpPrivacySummary(): Promise<DpdpPrivacySummaryResponse> {
  return requestJson("/auth/me/privacy-summary", DpdpPrivacySummarySchema);
}

export function exportMyDpdpData(): Promise<DpdpExportResponse> {
  return requestJson("/auth/me/export", DpdpExportSchema);
}

export function eraseMyDpdpAccount(payload: {
  password: string;
  confirm_phrase: string;
}): Promise<MessageResponse> {
  return requestJson("/auth/me", MessageResponseSchema, {
    method: "DELETE",
    body: payload,
  });
}

export function fetchAdminUpdateRuns(): Promise<UpdateRunItem[]> {
  return requestJson("/admin/updates/runs", z.array(UpdateRunSchema));
}

export function fetchAdminPackages(): Promise<DataPackageItem[]> {
  return requestJson("/admin/packages", z.array(DataPackageSchema));
}

export function adminBuildSignedPackage(payload: {
  version: string;
  edition_compatibility?: string;
}): Promise<DataPackageItem> {
  return requestJson("/admin/packages/build", DataPackageSchema, {
    method: "POST",
    body: payload,
  });
}

export function adminRevokePackage(
  packageDbId: string,
  reason: string
): Promise<DataPackageItem> {
  return requestJson(`/admin/packages/${packageDbId}/revoke`, DataPackageSchema, {
    method: "POST",
    body: { reason },
  });
}

export function verifySignedPackage(packageDbId: string): Promise<PackageVerificationResult> {
  return requestJson(`/updates/packages/${packageDbId}/verify`, PackageVerificationSchema, {
    method: "POST",
  });
}

export function getSignedPackageDownloadUrl(packageDbId: string): string {
  return `${API_BASE}/updates/packages/${packageDbId}/download`;
}

export function fetchAdminModels(): Promise<ModelCatalogueItem[]> {
  return requestJson("/admin/models", z.array(ModelCatalogueSchema));
}

export function adminUpsertModel(payload: {
  name: string;
  role: string;
  provider: string;
  model_format: string;
  version_tag: string;
  licence: string;
  sha256_digest?: string;
  offline_compatible?: boolean;
  supports_hindi?: boolean;
}): Promise<ModelCatalogueItem> {
  return requestJson("/admin/models", ModelCatalogueSchema, {
    method: "POST",
    body: payload,
  });
}

export function fetchOfflineStatus(): Promise<OfflineStatusResponse> {
  return requestJson("/offline/status", OfflineStatusSchema);
}

export function importOfflineSignedPackage(formData: FormData): Promise<OfflineImportResponse> {
  return requestJson("/offline/packages/import", OfflineImportResponseSchema, {
    method: "POST",
    body: formData,
  });
}

export function renameChatSession(sessionId: string, title: string): Promise<ChatSessionSummary> {
  return requestJson(`/chat/sessions/${sessionId}`, ChatSessionSummarySchema, {
    method: "PATCH",
    body: { title },
  });
}

export async function deleteChatSession(sessionId: string): Promise<void> {
  const headers: Record<string, string> = {};
  const csrf = readCsrfCookie() ?? inMemoryCsrfToken;
  if (csrf) {
    headers["X-CSRF-Token"] = csrf;
  }
  const response = await fetch(`${API_BASE}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    credentials: "include",
    headers,
  });
  if (!response.ok) {
    throw new ApiClientError("Failed to delete chat session.", response.status, "delete_failed");
  }
}

export const LocalCorpusUploadResultSchema = z.object({
  document_id: z.string(),
  title: z.string(),
  chunks_added: z.number(),
  duplicate: z.boolean(),
  warnings: z.array(z.string()),
});

export type LocalCorpusUploadResult = z.infer<typeof LocalCorpusUploadResultSchema>;

export function uploadLocalCorpusDocument(formData: FormData): Promise<LocalCorpusUploadResult> {
  return requestJson("/offline/corpus/upload", LocalCorpusUploadResultSchema, {
    method: "POST",
    body: formData,
  });
}

export function getOfflineBundleDownloadUrl(): string {
  return `${API_BASE}/offline/installer/bundle`;
}

export function getOfflineSftExportUrl(maxRows = 500): string {
  return `${API_BASE}/offline/corpus/export-sft?max_rows=${maxRows}`;
}

export const LocalModelsStateSchema = z.object({
  ollama_reachable: z.boolean(),
  ollama_installed_cli: z.boolean(),
  ollama_base_url: z.string(),
  installed_models: z.array(z.string()),
  active_model: z.string(),
  recommended_models: z.array(
    z.object({
      name: z.string(),
      ram: z.string(),
      note: z.string(),
    })
  ),
});

export type LocalModelsState = z.infer<typeof LocalModelsStateSchema>;

export function fetchOfflineModels(): Promise<LocalModelsState> {
  return requestJson("/offline/models", LocalModelsStateSchema);
}

export function selectOfflineModel(
  modelName: string
): Promise<{ active_model: string; message: string }> {
  return requestJson(
    "/offline/models/select",
    z.object({ active_model: z.string(), message: z.string() }),
    { method: "POST", body: { model_name: modelName } }
  );
}

export function importGgufOfflineModel(payload: {
  gguf_path: string;
  model_alias: string;
}): Promise<{ model_name: string; message: string }> {
  return requestJson(
    "/offline/models/import-gguf",
    z.object({ model_name: z.string(), message: z.string() }),
    { method: "POST", body: payload }
  );
}

export function pullOfflineModel(
  modelName: string
): Promise<{ model_name: string; message: string }> {
  return requestJson(
    "/offline/models/pull",
    z.object({ model_name: z.string(), message: z.string() }),
    { method: "POST", body: { model_name: modelName } }
  );
}

// ---------------------------------------------------------------------------
// 3-Agent Legal Workflow (Intake -> Hybrid RAG & Solver -> Sketch Flowcharts)
// ---------------------------------------------------------------------------

export const StatutoryDeadlineItemSchema = z.object({
  label: z.string(),
  legal_basis: z.string(),
  anchor_label: z.string().optional(),
  anchor_date: z.string().nullable().optional(),
  due_date: z.string().nullable().optional(),
  window_description: z.string(),
  status: z.string().optional(),
});

export const QuestionAnswerItemSchema = z.object({
  number: z.number(),
  question: z.string(),
  answer: z.string(),
  basis_citations: z.array(z.string()).optional(),
  answered_from_sources: z.boolean().optional(),
});

export const Agent1IntakeSchema = z.object({
  title: z.string(),
  cleaned_summary: z.string(),
  consultation_date: z.string().nullable().optional(),
  incident_date: z.string().nullable(),
  incident_date_end: z.string().nullable().optional(),
  incident_date_source: z.string().nullable(),
  arrest_date: z.string().nullable().optional(),
  filing_date: z.string().nullable().optional(),
  cheque_date: z.string().nullable().optional(),
  dishonour_date: z.string().nullable().optional(),
  notice_date: z.string().nullable().optional(),
  notice_receipt_date: z.string().nullable().optional(),
  criminal_regime: z.enum([
    "BNS_BNSS_BSA_2023",
    "IPC_CRPC_IEA_1872",
    "MIXED_TRANSITION",
    "UNSPECIFIED_DATE",
    "NON_CRIMINAL",
  ]),
  regime_explanation: z.string(),
  regime_breakdown: z.array(z.string()).optional(),
  legal_domains: z.array(
    z.enum(["constitution_public", "criminal_procedure", "civil_corporate", "tax_financial"])
  ),
  case_types: z.array(z.string()).optional(),
  detected_issues: z.array(z.string()),
  extracted_questions: z.array(z.string()).optional(),
  sub_queries: z.array(z.string()),
  missing_facts: z.array(z.string()),
  uploaded_pdf_filename: z.string().nullable(),
  uploaded_pdf_pages: z.number(),
  prompt_injection_warning: z.boolean(),
  planted_instructions: z.array(z.string()).optional(),
  suspicious_citations: z.array(z.string()).optional(),
  warnings: z.array(z.string()),
});

export const WorkflowCitationSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  title: z.string(),
  source_type: z.string(),
  authority_level: z.enum(["primary", "secondary"]),
  heading_path: z.string(),
  citation_label: z.string().nullable(),
  quoted_text: z.string(),
  quote_verified: z.boolean(),
  source_url: z.string().nullable(),
});

export const SimilarCaseBriefSchema = z.object({
  chunk_id: z.string(),
  title: z.string(),
  heading_path: z.string(),
  bucket: z.enum(["favourable", "unfavourable", "mixed"]),
  excerpt: z.string(),
  authority_level: z.enum(["primary", "secondary"]),
  source_url: z.string().nullable(),
  case_title: z.string().nullable().optional(),
  neutral_citation: z.string().nullable().optional(),
  decision_date: z.string().nullable().optional(),
  bench: z.string().nullable().optional(),
  outcome_label: z.string().nullable().optional(),
  issue_summary: z.string().nullable().optional(),
  how_decided: z.string().nullable().optional(),
  lesson_for_this_case: z.string().nullable().optional(),
});

export const LicensedBookChapterRefSchema = z.object({
  book_title: z.string(),
  edition_label: z.string(),
  chapter_number: z.number(),
  chapter_title: z.string(),
  page_range: z.string().nullable(),
  licence_type: z.string(),
  authority_level: z.literal("secondary"),
  excerpt: z.string(),
});

export const StrategyRoadmapItemSchema = z.object({
  phase: z.string(),
  title: z.string(),
  legal_basis: z.string(),
  action_steps: z.array(z.string()),
  caution: z.string(),
});

export const Agent2AnalysisSchema = z.object({
  model_name: z.string(),
  verification_status: z.string(),
  abstained: z.boolean(),
  executive_summary: z.string(),
  substantive_laws: z.string(),
  procedural_analysis: z.string(),
  evidence_analysis: z.string(),
  defenses_and_remedies: z.string(),
  limitations: z.string(),
  qualitative_strength: z.enum([
    "strongly_supported",
    "moderately_supported",
    "insufficient_information",
    "significant_adverse_issues",
  ]),
  strength_explanation: z.string(),
  numeric_win_probability: z.null(),
  win_probability_policy: z.string(),
  question_answers: z.array(QuestionAnswerItemSchema).optional(),
  statutory_deadlines: z.array(StatutoryDeadlineItemSchema).optional(),
  flagged_input_citations: z.array(z.string()).optional(),
  required_documents: z.array(z.string()),
  strategy_roadmap: z.array(StrategyRoadmapItemSchema),
  similar_cases_favourable: z.array(SimilarCaseBriefSchema),
  similar_cases_unfavourable: z.array(SimilarCaseBriefSchema),
  similar_cases_mixed: z.array(SimilarCaseBriefSchema),
  reference_reports: z.array(WorkflowCitationSchema).optional(),
  licensed_book_chapters: z.array(LicensedBookChapterRefSchema),
  book_library_note: z.string(),
  citations: z.array(WorkflowCitationSchema),
  rejected_citations_count: z.number(),
  unverified_quotes_stripped: z.number(),
  warnings: z.array(z.string()),
});

export const FlowchartNodeSchema = z.object({
  id: z.string(),
  title: z.string(),
  body: z.string(),
  tone: z.enum(["cream", "amber", "sage", "sky", "rose", "slate"]),
  col: z.number(),
  row: z.number(),
});

export const FlowchartEdgeSchema = z.object({
  source: z.string(),
  target: z.string(),
  label: z.string(),
});

export const FlowchartDiagramSchema = z.object({
  id: z.string(),
  title: z.string(),
  subtitle: z.string(),
  nodes: z.array(FlowchartNodeSchema),
  edges: z.array(FlowchartEdgeSchema),
  svg: z.string(),
});

export const WorkflowAnalysisResponseSchema = z.object({
  run_id: z.string(),
  session_id: z.string().nullable().optional(),
  intake: Agent1IntakeSchema,
  analysis: Agent2AnalysisSchema,
  flowcharts: z.array(FlowchartDiagramSchema),
  disclaimer: z.string(),
});

export type WorkflowAnalysisResponse = z.infer<typeof WorkflowAnalysisResponseSchema>;
export type FlowchartDiagram = z.infer<typeof FlowchartDiagramSchema>;

export function runThreeAgentWorkflow(formData: FormData): Promise<WorkflowAnalysisResponse> {
  return requestJson("/workflow/analyze", WorkflowAnalysisResponseSchema, {
    method: "POST",
    body: formData,
  });
}

export async function downloadWorkflowPdf(payload: WorkflowAnalysisResponse): Promise<Blob> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const csrf = readCsrfCookie() ?? inMemoryCsrfToken;
  if (csrf) {
    headers["X-CSRF-Token"] = csrf;
  }
  const response = await fetch(`${API_BASE}/workflow/pdf`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const errText = await response.text().catch(() => "PDF export failed.");
    throw new ApiClientError(errText, response.status, "pdf_export_failed");
  }
  return response.blob();
}

export const TrainingFeedbackResponseSchema = z.object({
  id: z.string(),
  rating: z.enum(["up", "down"]),
  training_consent: z.boolean(),
  pii_redacted: z.boolean(),
});

export type TrainingFeedbackResponse = z.infer<typeof TrainingFeedbackResponseSchema>;

export function submitTrainingFeedback(payload: {
  message_id: string;
  rating: "up" | "down";
  training_consent: boolean;
  correction_note?: string;
  domain_tag?: string;
}): Promise<TrainingFeedbackResponse> {
  return requestJson("/assistant/feedback", TrainingFeedbackResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
