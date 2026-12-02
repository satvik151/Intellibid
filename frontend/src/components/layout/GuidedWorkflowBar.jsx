import React from 'react';
import { Link } from 'react-router-dom';
import { Check, Lock } from 'lucide-react';

export function GuidedWorkflowBar({
  projectId,
  documents = [],
  contractors = [],
  tenderAnalysis = null,
  stages = null,
  latestRun = null,
}) {
  if (!projectId) return null;

  const hasTenderDocs = documents.some((d) => d.document_type === 'tender' || d.document_type === 'boq');
  const hasExtraction = Boolean(tenderAnalysis);
  const criteriaApproved = tenderAnalysis?.tender_summary?.review_status === 'approved';
  const hasContractorsAndBids =
    contractors.length > 0 && documents.some((d) => d.contractor_id);
  const techDone =
    latestRun && ['completed', 'partial_success'].includes(latestRun.status);
  const finUnlocked = Boolean(stages?.financial_stage_unlocked);
  const backendStages = tenderAnalysis?.tender_summary?.evaluation_stages || [];

  const steps = [
    { label: '1. Project Setup', done: true, to: `/projects/${projectId}` },
    { label: '2. Tender & BOQ', done: hasTenderDocs, to: `/projects/${projectId}/documents` },
    { label: '3. Extraction', done: hasExtraction, to: `/projects/${projectId}/tender` },
    { label: '4. Criteria Gate', done: criteriaApproved, to: `/projects/${projectId}/criteria` },
    { label: '5. Contractors & Bids', done: hasContractorsAndBids, to: `/projects/${projectId}/contractors` },
    { label: '6. Technical Eval', done: Boolean(techDone), to: `/projects/${projectId}/evaluation` },
    {
      label: finUnlocked ? '7. Financial Unlocked' : '7. Financial Lock',
      done: finUnlocked,
      locked: !finUnlocked,
      to: `/projects/${projectId}/stages`,
    },
    { label: '8. Comparison & Reports', done: Boolean(techDone), to: `/projects/${projectId}/reports` },
  ];

  return (
    <div className="mb-4 rounded-md border border-[#E2E8F0] bg-white px-4 py-3 no-print">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
          Procurement Workflow Sequence
        </span>
        {backendStages.length > 0 && (
          <span className="text-xs text-[#64748B]">
            Tender-Defined Stages: {backendStages.map((s) => s.stage_name).join(' -> ')}
          </span>
        )}
      </div>
      <nav aria-label="Project workflow steps" className="flex flex-wrap items-center gap-1.5">
        {steps.map((step) => (
          <Link
            key={step.label}
            to={step.to}
            className={`focus-ring inline-flex items-center gap-1 rounded border px-2.5 py-1 text-xs font-medium transition-colors ${
              step.done
                ? 'border-emerald-200 bg-emerald-50 text-[#15803D] hover:bg-emerald-100'
                : step.locked
                  ? 'border-amber-200 bg-amber-50 text-[#B45309] hover:bg-amber-100'
                  : 'border-[#E2E8F0] bg-slate-50 text-[#475569] hover:bg-slate-100'
            }`}
          >
            {step.done ? (
              <Check className="h-3 w-3 shrink-0" aria-hidden="true" />
            ) : step.locked ? (
              <Lock className="h-3 w-3 shrink-0" aria-hidden="true" />
            ) : null}
            {step.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
