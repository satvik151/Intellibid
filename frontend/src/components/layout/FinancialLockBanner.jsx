import React from 'react';
import { Link } from 'react-router-dom';
import { Lock, ArrowRight } from 'lucide-react';

export function FinancialLockBanner({ projectId, stages, message }) {
  if (!stages || stages.financial_stage_unlocked) return null;
  const restrictedCount = stages.restricted_document_ids?.length || 0;

  return (
    <div
      role="region"
      aria-label="Financial stage restriction notice"
      className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-amber-950"
    >
      <div className="flex items-start gap-2.5">
        <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" aria-hidden="true" />
        <div>
          <div className="text-sm font-semibold">
            Financial Submissions Locked ({restrictedCount} restricted document
            {restrictedCount === 1 ? '' : 's'})
          </div>
          <p className="mt-0.5 text-xs leading-relaxed">
            {message ||
              'Financial submissions are locked until the required technical review is completed and financial access is authorized.'}{' '}
            ({stages.gate_notice || 'Application workflow gate only; does not establish legal tender custody.'})
          </p>
        </div>
      </div>
      {projectId && (
        <Link
          to={`/projects/${projectId}/stages`}
          className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#172554] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1e3a8a]"
        >
          Manage Stage Authorization
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}
