import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { AppShell } from './components/layout/AppShell';
import { LoadingState } from './components/ui/Primitives';
import { OverviewPage } from './pages/Overview/OverviewPage';
import { ProjectsPage } from './pages/Projects/ProjectsPage';
import { ProjectOverviewPage } from './pages/ProjectWorkspace/ProjectOverviewPage';
import { DocumentsPage } from './pages/Documents/DocumentsPage';
import { BOQExplorerPage } from './pages/Documents/BOQExplorerPage';
import { TenderIntelligencePage } from './pages/TenderIntelligence/TenderIntelligencePage';
import { CriteriaReviewPage } from './pages/CriteriaReview/CriteriaReviewPage';
import { ContractorsPage } from './pages/Contractors/ContractorsPage';
import { StageAuthorizationPage } from './pages/Stages/StageAuthorizationPage';
import { EvaluationHubPage } from './pages/Evaluation/EvaluationHubPage';
import { CommercialTermsPage } from './pages/CommercialTerms/CommercialTermsPage';
import { HistoryPage } from './pages/History/HistoryPage';
import { SystemStatusPage } from './pages/System/SystemStatusPage';

const TechnicalCompliancePage = lazy(() =>
  import('./pages/TechnicalCompliance/TechnicalCompliancePage').then((m) => ({
    default: m.TechnicalCompliancePage,
  }))
);
const EligibilityDocsPage = lazy(() =>
  import('./pages/Eligibility/EligibilityDocsPage').then((m) => ({
    default: m.EligibilityDocsPage,
  }))
);
const RiskRegisterPage = lazy(() =>
  import('./pages/Risks/RiskRegisterPage').then((m) => ({
    default: m.RiskRegisterPage,
  }))
);

const FinancialAnalysisPage = lazy(() =>
  import('./pages/FinancialAnalysis/FinancialAnalysisPage').then((m) => ({
    default: m.FinancialAnalysisPage,
  }))
);
const BOQComparisonPage = lazy(() =>
  import('./pages/BOQComparison/BOQComparisonPage').then((m) => ({
    default: m.BOQComparisonPage,
  }))
);
const TimelinePage = lazy(() =>
  import('./pages/Timeline/TimelinePage').then((m) => ({ default: m.TimelinePage }))
);
const PrintableReportPage = lazy(() =>
  import('./pages/Reports/PrintableReportPage').then((m) => ({
    default: m.PrintableReportPage,
  }))
);

function LazyRoute({ children }) {
  return <Suspense fallback={<LoadingState message="Loading module..." />}>{children}</Suspense>;
}

function NotFoundPage() {
  return (
    <div className="rounded-md border border-[#E2E8F0] bg-white p-8 text-center">
      <h1 className="text-lg font-semibold text-[#0F172A]">Route Not Found</h1>
      <p className="mt-1 text-xs text-[#64748B]">
        The requested procurement workspace view does not exist.
      </p>
      <Link
        to="/"
        className="focus-ring mt-4 inline-block rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white"
      >
        Return to Overview
      </Link>
    </div>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="system" element={<SystemStatusPage />} />

        <Route path="projects/:projectId" element={<ProjectOverviewPage />} />
        <Route path="projects/:projectId/documents" element={<DocumentsPage />} />
        <Route path="projects/:projectId/boq" element={<BOQExplorerPage />} />
        <Route path="projects/:projectId/tender" element={<TenderIntelligencePage />} />
        <Route path="projects/:projectId/criteria" element={<CriteriaReviewPage />} />
        <Route path="projects/:projectId/contractors" element={<ContractorsPage />} />
        <Route path="projects/:projectId/stages" element={<StageAuthorizationPage />} />
        <Route path="projects/:projectId/evaluation" element={<EvaluationHubPage />} />
        <Route
          path="projects/:projectId/financial"
          element={
            <LazyRoute>
              <FinancialAnalysisPage />
            </LazyRoute>
          }
        />
        <Route
          path="projects/:projectId/boq-comparison"
          element={
            <LazyRoute>
              <BOQComparisonPage />
            </LazyRoute>
          }
        />
        <Route
          path="projects/:projectId/technical"
          element={
            <LazyRoute>
              <TechnicalCompliancePage />
            </LazyRoute>
          }
        />
        <Route
          path="projects/:projectId/eligibility"
          element={
            <LazyRoute>
              <EligibilityDocsPage />
            </LazyRoute>
          }
        />
        <Route
          path="projects/:projectId/timeline"
          element={
            <LazyRoute>
              <TimelinePage />
            </LazyRoute>
          }
        />
        <Route path="projects/:projectId/commercial" element={<CommercialTermsPage />} />
        <Route
          path="projects/:projectId/risks"
          element={
            <LazyRoute>
              <RiskRegisterPage />
            </LazyRoute>
          }
        />
        <Route
          path="projects/:projectId/reports"
          element={
            <LazyRoute>
              <PrintableReportPage />
            </LazyRoute>
          }
        />
        <Route path="projects/:projectId/history" element={<HistoryPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <WorkspaceProvider>
        <AppRoutes />
      </WorkspaceProvider>
    </BrowserRouter>
  );
}
