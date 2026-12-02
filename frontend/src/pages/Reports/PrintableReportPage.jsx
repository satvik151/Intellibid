import React from 'react';
import { useParams } from 'react-router-dom';
import { Lock, Printer } from 'lucide-react';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatDateTime, formatMoney } from '../../utils/formatters';

export function PrintableReportPage() {
  const { projectId } = useParams();
  const { bundle } = useWorkspace();
  const { project, stages, history, analysisResult } = bundle;

  const hasRestricted = (stages?.restricted_document_ids?.length || 0) > 0;
  const finUnlocked = Boolean(stages?.financial_stage_unlocked);
  const financialLocked = hasRestricted && !finUnlocked;

  const ts = analysisResult?.tender_summary;
  const currency = ts?.currency || project?.currency || 'INR';
  const evals = analysisResult?.contractor_evaluations || [];
  const reviewEvents = history?.review_events || [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Printable Evaluation Report"
        subtitle="Audit-ready browser print summary compiled directly from persisted IntelliBid analysis records."
        actions={
          <button
            type="button"
            onClick={() => window.print()}
            className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#172554] px-4 py-2 text-xs font-medium text-white hover:bg-[#1e3a8a]"
          >
            <Printer className="h-4 w-4" aria-hidden="true" />
            Print / Save as PDF via Browser
          </button>
        }
      />

      <NoticeBanner tone="info" title="Phase Boundary Notice">
        Binary server-side PDF/XLSX export generation is scheduled for Phase 4. Use browser Print (`Ctrl+P` / Print button above) for formatted evaluation reports without fabricated export buttons.
      </NoticeBanner>

      {!analysisResult ? (
        <EmptyState
          title="No Saved Evaluation Run to Print"
          description={`Complete an evaluation run for project ${projectId} before printing a report.`}
        />
      ) : (
        <div className="space-y-4 text-xs">
          <Card title="1. Project & Tender Summary">
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div><dt className="text-[#64748B]">Project</dt><dd className="font-semibold">{ts.project_title}</dd></div>
              <div><dt className="text-[#64748B]">Tender Ref</dt><dd className="font-medium">{ts.tender_reference || 'Unavailable'}</dd></div>
              <div><dt className="text-[#64748B]">Authority</dt><dd className="font-medium">{ts.issuing_authority || 'Unavailable'}</dd></div>
              <div><dt className="text-[#64748B]">Analysis ID / Date</dt><dd className="font-mono">{analysisResult.analysis_id} · {formatDateTime(analysisResult.created_at)}</dd></div>
              <div><dt className="text-[#64748B]">Analysis Status</dt><dd><StatusBadge status={analysisResult.status} /></dd></div>
              <div><dt className="text-[#64748B]">Estimated Budget</dt><dd className="font-mono">{formatMoney(ts.estimated_budget, currency)}</dd></div>
              <div><dt className="text-[#64748B]">Completion Duration</dt><dd>{ts.completion_duration ? `${ts.completion_duration} ${ts.completion_duration_unit || ''}` : 'Unavailable'}</dd></div>
              <div><dt className="text-[#64748B]">Model Used</dt><dd>{analysisResult.model_metadata?.model || 'Local Ollama'}</dd></div>
            </dl>
          </Card>

          <Card title={`2. Approved Evaluation Criteria (${ts.criteria.filter((c) => c.review_status !== 'removed').length})`}>
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
              <thead>
                <tr className="bg-slate-50 text-[11px] text-[#64748B]">
                  <th className="px-2 py-1.5">ID</th>
                  <th className="px-2 py-1.5">Category</th>
                  <th className="px-2 py-1.5">Requirement</th>
                  <th className="px-2 py-1.5">Expected</th>
                  <th className="px-2 py-1.5">State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {ts.criteria.map((c) => (
                  <tr key={c.criterion_id}>
                    <td className="px-2 py-1.5 font-mono">{c.criterion_id}</td>
                    <td className="px-2 py-1.5 capitalize">{c.category}</td>
                    <td className="px-2 py-1.5">{c.title}</td>
                    <td className="px-2 py-1.5">{c.expected_value || '—'} {c.expected_unit || ''}</td>
                    <td className="px-2 py-1.5">{c.review_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card title="3. Contractor Compliance & Financial Comparison">
            {financialLocked && (
              <div className="mb-3 flex items-center gap-2 rounded border border-amber-300 bg-amber-50 p-2 text-[#B45309]">
                <Lock className="h-4 w-4" aria-hidden="true" />
                <span>Financial totals are withheld in this printed report because the financial stage remains locked.</span>
              </div>
            )}
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
              <thead>
                <tr className="bg-slate-50 text-[11px] text-[#64748B]">
                  <th className="px-2 py-1.5">Contractor</th>
                  <th className="px-2 py-1.5">Eval Status</th>
                  <th className="px-2 py-1.5">Meets</th>
                  <th className="px-2 py-1.5">Deviations</th>
                  <th className="px-2 py-1.5">Insufficient</th>
                  <th className="px-2 py-1.5 text-right">Quoted Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {evals.map((ev) => (
                  <tr key={ev.contractor_id}>
                    <td className="px-2 py-1.5 font-medium">{ev.contractor_profile?.contractor_name || ev.contractor_id}</td>
                    <td className="px-2 py-1.5">{ev.evaluation_status}</td>
                    <td className="px-2 py-1.5">{ev.mandatory_criteria_summary?.meets_requirement ?? 0}</td>
                    <td className="px-2 py-1.5">{ev.mandatory_criteria_summary?.deviation ?? 0}</td>
                    <td className="px-2 py-1.5">{ev.mandatory_criteria_summary?.insufficient_evidence ?? 0}</td>
                    <td className="px-2 py-1.5 text-right font-mono">
                      {financialLocked
                        ? 'Locked'
                        : formatMoney(ev.financial_summary?.grand_total ?? ev.financial_summary?.quoted_amount, currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card title={`4. Audit Trail & Human Reviews (${reviewEvents.length})`}>
            {reviewEvents.length === 0 ? (
              <p className="text-[#64748B]">No manual review events recorded for this project.</p>
            ) : (
              <ul className="divide-y divide-[#E2E8F0]">
                {reviewEvents.map((ev) => (
                  <li key={ev.review_event_id} className="py-1.5">
                    <span className="font-mono font-semibold">{ev.event_type}</span> ·{' '}
                    <span>{formatDateTime(ev.created_at)}</span>
                    {ev.event_payload?.reviewer_notes && ` — ${ev.event_payload.reviewer_notes}`}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
