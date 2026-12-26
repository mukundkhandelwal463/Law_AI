import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "../components/Layout";
import { AuthProvider } from "../lib/authContext";
import { createQueryClient } from "../lib/queryClient";
import { AdminBooksPage } from "../pages/AdminBooksPage";
import { AdminIngestionPage } from "../pages/AdminIngestionPage";
import { AdminJudgmentsPage } from "../pages/AdminJudgmentsPage";
import { AdminLegislationPage } from "../pages/AdminLegislationPage";
import { AdminPage } from "../pages/AdminPage";
import { AdminReviewDetailPage } from "../pages/AdminReviewDetailPage";
import { AdminUpdatesPage } from "../pages/AdminUpdatesPage";
import { AssistantPage } from "../pages/AssistantPage";
import { BooksLibraryPage } from "../pages/BooksLibraryPage";
import { CasesPage } from "../pages/CasesPage";
import { CaseWorkspacePage } from "../pages/CaseWorkspacePage";
import { ConstitutionPage } from "../pages/ConstitutionPage";
import { DashboardPage } from "../pages/DashboardPage";
import { ForgotPasswordPage } from "../pages/ForgotPasswordPage";
import { JudgmentDetailPage } from "../pages/JudgmentDetailPage";
import { JudgmentSearchPage } from "../pages/JudgmentSearchPage";
import { LegalDocumentsPage } from "../pages/LegalDocumentsPage";
import { LegalResearchPage } from "../pages/LegalResearchPage";
import { LegislationPage } from "../pages/LegislationPage";
import { LoginPage } from "../pages/LoginPage";
import { OfflinePage } from "../pages/OfflinePage";
import { PrivacyPage } from "../pages/PrivacyPage";
import { ResetPasswordPage } from "../pages/ResetPasswordPage";
import { SignupPage } from "../pages/SignupPage";
import { StatusPage } from "../pages/StatusPage";
import { TermsPage } from "../pages/TermsPage";
import { VerifyEmailPage } from "../pages/VerifyEmailPage";
import { WebsitePage } from "../pages/WebsitePage";

interface AppProps {
  queryClient?: QueryClient;
}

export function App({ queryClient }: AppProps) {
  const [defaultClient] = useState(() => queryClient ?? createQueryClient());

  return (
    <QueryClientProvider client={defaultClient}>
      <AuthProvider>
        <BrowserRouter>
          <Layout>
            <Routes>
              <Route path="/" element={<Navigate to="/assistant" replace />} />
              <Route path="/website" element={<WebsitePage />} />
              <Route path="/download" element={<Navigate to="/offline" replace />} />
              <Route path="/research" element={<LegalResearchPage />} />
              <Route path="/assistant" element={<AssistantPage />} />
              <Route path="/workflow" element={<Navigate to="/assistant" replace />} />
              <Route path="/status" element={<StatusPage />} />
              <Route path="/constitution" element={<ConstitutionPage />} />
              <Route path="/legislation" element={<LegislationPage />} />
              <Route path="/legislation/:actId" element={<LegislationPage />} />
              <Route path="/judgments" element={<JudgmentSearchPage />} />
              <Route path="/judgments/:judgmentId" element={<JudgmentDetailPage />} />
              <Route path="/books" element={<BooksLibraryPage />} />
              <Route path="/library" element={<LegalDocumentsPage />} />
              <Route path="/offline" element={<OfflinePage />} />
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route path="/terms" element={<TermsPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/signup" element={<SignupPage />} />
              <Route path="/verify-email" element={<VerifyEmailPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/cases" element={<CasesPage />} />
              <Route path="/cases/:caseId" element={<CaseWorkspacePage />} />
              <Route path="/admin" element={<AdminPage />} />
              <Route path="/admin/ingestion" element={<AdminIngestionPage />} />
              <Route path="/admin/legislation" element={<AdminLegislationPage />} />
              <Route path="/admin/judgments" element={<AdminJudgmentsPage />} />
              <Route path="/admin/books" element={<AdminBooksPage />} />
              <Route path="/admin/updates" element={<AdminUpdatesPage />} />
              <Route path="/admin/review/:documentId" element={<AdminReviewDetailPage />} />
            </Routes>
          </Layout>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
