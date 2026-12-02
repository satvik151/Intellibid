import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  BarChart3,
  CheckSquare,
  FileSpreadsheet,
  Play,
  Printer,
  RotateCcw,
  ShieldCheck,
} from 'lucide-react';
import { evaluationApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import { FinancialLockBanner } from '../../components/layout/FinancialLockBanner';
import {
  Card,
  EmptyState,
  ErrorBanner,
  MetricCard,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatDateTime, formatMoney } from '../../utils/formatters';

const TERMINAL = new Set(['completed', 'partial_success', 'failed']);

export function EvaluationHubPage() {
  const { projectId } = useParams();
  const { bundle, loadProjectBundle, setBundle } = useWorkspace();
  const {
    project,
    documents = [],
    contractors = [],
    tenderAnalysis,
    stages,
    history,
    activeProgress,
    analysisResult,
  } = bundle;

  const [starting, setStarting] = useState(false);
  const [retryingId, setRetryingId] = useState(null);
  const [error, setError] = useState(null);

  const isRunning = activeProgress && !TERMINAL.has(activeProgress.status);
  const criteriaApproved = tenderAnalysis?.tender_summary?.review_status === 'approved';
  const finUnlocked = Boolean(stages?.financial_stage_unlocked);
  const hasRestrictedDocs = (stages?.restricted_document_ids?.length || 0) > 0;
  const hideFinancials = hasRestrictedDocs && !finUnlocked;

  const handleStart = async () => {
    setStarting(true);
    setError(null);
    try {
      const prog = await evaluationApi.start(
        projectId,
        tenderAnalysis?.tender_analysis_id || null
      );
      setBundle((prev) => ({
        ...prev,
        activeProgress: prog,
        selectedAnalysisId: prog.analysis_id,
      }));
    } catch (err) {
      setError(err);
    } finally {
      setStarting(false);
    }
  };

  const handleRetryContractor = async (contractorId) => {
    if (!analysisResult?.analysis_id) return;
    setRetryingId(contractorId);
    setError(null);
    try {
      await evaluationApi.retryContractor(analysisResult.analysis_id, contractorId);
      await loadProjectBundle(projectId, { preferredAnalysisId: analysisResult.analysis_id });
    } catch (err) {
      setError(err);
    } finally {
      setRetryingId(null);
    }
  };

  const currency = analysisResult?.tender_summary?.currency || project?.currency || 'INR';
  const latestRun = history?.evaluation_runs?.[0] || null;
  const contractorEvals = analysisResult?.contractor_evaluations || [];
  const totalReviewNeeded = contractorEvals.reduce(
    (sum, ev) =>
      sum + (ev.criterion_findings || []).filter((f) => f.requires_human_review).length,
    0
  );
  const totalDeviations = contractorEvals.reduce(
    (sum, ev) =>
      sum + (ev.criterion_findings || []).filter((f) => f.status === 'Deviation').length,
    0
  );
  const totalScopeGaps = contractorEvals.reduce(
    (sum, ev) =>
      sum +
      (ev.scope_findings || []).filter((s) =>
        ['Excluded', 'Partial', 'Unclear', 'Not Found'].includes(s.status)
      ).length,
    0
  );

  return (
    <div>
      <PageHeader
        title="Evaluation Orchestration & Overview"
        subtitle="Sequential contractor evaluation using hybrid FAISS retrieval, deterministic rules, and bounded local Ollama inference."
        actions={
          <>
            <button
              type="button"
              onClick={handleStart}
              disabled={starting || isRunning || !criteriaApproved || contractors.length === 0}
              className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {isRunning
                ? 'Evaluation In Progress...'
                : starting
                  ? 'Starting Run...'
                  : 'Start Contractor Evaluation'}
            </button>
            {analysisResult && (
              <Link
                to={`/projects/${projectId}/reports?analysisId=${analysisResult.analysis_id}`}
                className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#172554] hover:bg-slate-50"
              >
                <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                Printable Report
              </Link>
            )}
          </>
        }
      />

      <GuidedWorkflowBar
        projectId={projectId}
        documents={documents}
        contractors={contractors}
        tenderAnalysis={tenderAnalysis}
        stages={stages}
        latestRun={latestRun}
      />

      <FinancialLockBanner projectId={projectId} stages={stages} />

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}

      {!criteriaApproved && (
        <NoticeBanner tone="warning" title="Criteria Approval Required">
          Contractor evaluation is blocked until requirements review is approved.{' '}
          <Link to={`/projects/${projectId}/criteria`} className="underline font-semibold">
            Open Requirements Review
          </Link>
        </NoticeBanner>
      )}

      {activeProgress && (
        <Card
          title={`Execution Telemetry — ${activeProgress.analysis_id}`}
          subtitle={`Last updated ${formatDateTime(activeProgress.updated_at)} · Refresh-safe backend polling`}
          className="mb-4"
        >
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
            <div>
              <div className="text-[#64748B]">Stage Status</div>
              <div className="mt-1">
                <StatusBadge status={activeProgress.status} />
              </div>
            </div>
            <div>
              <div className="text-[#64748B]">Contractors</div>
              <div className="mt-1 font-semibold tabular-nums">
                {activeProgress.completed_contractors} completed / {activeProgress.total_contractors} total
              </div>
            </div>
            <div>
              <div className="text-[#64748B]">Failed</div>
              <div className="mt-1 font-semibold tabular-nums text-[#B91C1C]">
                {activeProgress.failed_contractors}
              </div>
            </div>
            <div>
              <div className="text-[#64748B]">Pending</div>
              <div className="mt-1 font-semibold tabular-nums">
                {Math.max(
                  0,
                  activeProgress.total_contractors -
                    activeProgress.completed_contractors -
                    activeProgress.failed_contractors
                )}
              </div>
            </div>
            <div>
              <div className="text-[#64748B]">Active Contractor</div>
              <div className="mt-1 font-medium truncate">
                {activeProgress.current_contractor_name || (isRunning ? 'Initializing...' : 'Idle')}
              </div>
            </div>
            <div>
              <div className="text-[#64748B]">LLM Requests / Cache</div>
              <div className="mt-1 font-mono text-[11px] tabular-nums">
                {activeProgress.metrics?.inference_requests ?? 0} req · {activeProgress.metrics?.cache_hits ?? 0} hits
              </div>
            </div>
          </div>
          {activeProgress.error_message && (
            <p className="mt-3 rounded border border-red-200 bg-red-50 p-2 text-xs text-[#B91C1C]">
              {activeProgress.error_message}
            </p>
          )}
        </Card>
      )}

      {!analysisResult ? (
        <EmptyState
          icon={Activity}
          title={isRunning ? 'Evaluation Running on Local Ollama' : 'No Persisted Evaluation Results Yet'}
          description={
            isRunning
              ? 'This workspace remains interactive while the backend evaluates contractors sequentially. Progress restores automatically if you refresh.'
              : 'Ensure criteria are approved and at least one contractor is registered, then click Start Contractor Evaluation.'
          }
        />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard
              title="Contractors Evaluated"
              value={contractorEvals.length}
              subtitle={`Run status: ${analysisResult.status}`}
            />
            <MetricCard
              title="Approved Criteria"
              value={analysisResult.tender_summary.criteria.filter((c) => c.review_status !== 'removed').length}
              subtitle="Evaluated baseline"
            />
            <MetricCard
              title="Findings Needing Review"
              value={totalReviewNeeded}
              tone={totalReviewNeeded > 0 ? 'warning' : 'success'}
            />
            <MetricCard
              title="Technical Deviations"
              value={totalDeviations}
              tone={totalDeviations > 0 ? 'error' : 'success'}
            />
            <MetricCard
              title="Scope Gaps / Unclear"
              value={totalScopeGaps}
              tone={totalScopeGaps > 0 ? 'purple' : 'success'}
            />
          </div>

          <NoticeBanner tone="info" title="Procurement Decision-Support Notice">
            IntelliBid surfaces deterministic calculations, compliance deviations, and missing evidence for accountable human evaluation. It never ranks a "best contractor" or issues automatic contract awards.
          </NoticeBanner>

          <Card title="Explore Detailed Comparison Views">
            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3 lg:grid-cols-6">
              <Link to={`/projects/${projectId}/financial`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <BarChart3 className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                Financial Dashboard
              </Link>
              <Link to={`/projects/${projectId}/boq-comparison`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <FileSpreadsheet className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                BOQ Comparison
              </Link>
              <Link to={`/projects/${projectId}/technical`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <ShieldCheck className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                Technical & Scope
              </Link>
              <Link to={`/projects/${projectId}/eligibility`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <CheckSquare className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                Eligibility, Docs & Equip
              </Link>
              <Link to={`/projects/${projectId}/timeline`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <Activity className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                Timeline
              </Link>
              <Link to={`/projects/${projectId}/risks`} className="focus-ring flex items-center gap-2 rounded border border-[#E2E8F0] p-2.5 font-medium hover:bg-slate-50">
                <AlertOctagon className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                Risk Register
              </Link>
            </div>
          </Card>

          <Card title="Contractor Evaluation Summary Matrix" bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-4 py-2.5">Contractor</th>
                    <th className="px-4 py-2.5">Eval Status</th>
                    <th className="px-4 py-2.5">Meets</th>
                    <th className="px-4 py-2.5">Deviations</th>
                    <th className="px-4 py-2.5">Insufficient</th>
                    <th className="px-4 py-2.5">Review Req</th>
                    <th className="px-4 py-2.5 text-right">Comparable Quoted ({currency})</th>
                    <th className="px-4 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {contractorEvals.map((ev) => {
                    const summary = ev.mandatory_criteria_summary || {};
                    const fin = ev.financial_summary || {};
                    return (
                      <tr key={ev.contractor_id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-medium text-[#0F172A]">
                          {ev.contractor_profile?.contractor_name || ev.contractor_id}
                          {ev.error_message && (
                            <div className="mt-0.5 text-[11px] text-[#B91C1C]">{ev.error_message}</div>
                          )}
                        </td>
                        <td className="px-4 py-2.5">
                          <StatusBadge status={ev.evaluation_status} />
                        </td>
                        <td className="px-4 py-2.5 tabular-nums text-[#15803D] font-semibold">
                          {summary.meets_requirement ?? 0}
                        </td>
                        <td className="px-4 py-2.5 tabular-nums text-[#B91C1C] font-semibold">
                          {summary.deviation ?? 0}
                        </td>
                        <td className="px-4 py-2.5 tabular-nums text-[#7C3AED]">
                          {summary.insufficient_evidence ?? 0}
                        </td>
                        <td className="px-4 py-2.5 tabular-nums text-[#B45309]">
                          {summary.requires_review ?? 0}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums">
                          {hideFinancials
                            ? 'Locked (Financial Stage)'
                            : formatMoney(fin.grand_total ?? fin.quoted_amount, currency)}
                        </td>
                        <td className="px-4 py-2.5 text-right whitespace-nowrap">
                          <div className="flex justify-end gap-1.5">
                            <Link
                              to={`/projects/${projectId}/technical?contractorId=${ev.contractor_id}`}
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-[#2563EB] hover:bg-blue-50"
                            >
                              Inspect Findings
                            </Link>
                            {ev.evaluation_status === 'failed' && (
                              <button
                                type="button"
                                disabled={retryingId === ev.contractor_id}
                                onClick={() => handleRetryContractor(ev.contractor_id)}
                                className="focus-ring inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-[#B91C1C]"
                              >
                                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                                {retryingId === ev.contractor_id ? 'Retrying...' : 'Retry'}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
