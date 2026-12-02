import React, { useState } from 'react';
import { useParams } from 'react-router-dom';
import { Lock, ShieldCheck, Unlock } from 'lucide-react';
import { projectsApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import {
  Card,
  ErrorBanner,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

export function StageAuthorizationPage() {
  const { projectId } = useParams();
  const { bundle, loadProjectBundle } = useWorkspace();
  const { documents = [], contractors = [], tenderAnalysis, stages, history } = bundle;

  const [confirmed, setConfirmed] = useState(false);
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const lockedIds = new Set(stages?.restricted_document_ids || []);
  const lockedDocs = documents.filter((d) => lockedIds.has(d.document_id) || d.stage_restricted);
  const tenderStages = tenderAnalysis?.tender_summary?.evaluation_stages || [];
  const latestRun = history?.evaluation_runs?.[0] || null;

  const handleUnlock = async (e) => {
    e.preventDefault();
    if (!confirmed || !notes.trim()) {
      setError('Both explicit technical responsiveness confirmation checkbox and reviewer notes are required.');
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await projectsApi.unlockFinancial(projectId, {
        technical_responsiveness_confirmed: true,
        reviewer_notes: notes.trim(),
      });
      setNotice('Financial evaluation stage unlocked and restricted documents parsed. Audit event logged cleanly.');
      setConfirmed(false);
      setNotes('');
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Tender Evaluation Stages & Financial Stage Lock"
        subtitle="Manage tender-prescribed evaluation sequencing and financial envelope access authorization."
      />

      <GuidedWorkflowBar
        projectId={projectId}
        documents={documents}
        contractors={contractors}
        tenderAnalysis={tenderAnalysis}
        stages={stages}
        latestRun={latestRun}
      />

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && (
        <NoticeBanner tone="success" title="Stage Authorization Recorded">
          {notice}
        </NoticeBanner>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card
          title="Financial Stage Access Gate"
          subtitle={stages?.gate_notice || 'Application workflow gate only; does not establish legal tender custody.'}
        >
          <div className="space-y-4 text-xs">
            <div className="flex items-center justify-between rounded border border-[#E2E8F0] bg-slate-50 p-3">
              <div>
                <div className="text-[#64748B]">Current Gate Stage</div>
                <div className="mt-0.5 font-mono font-semibold text-[#0F172A]">
                  {stages?.current_stage || 'technical_review'}
                </div>
              </div>
              {stages?.financial_stage_unlocked ? (
                <StatusBadge status="completed" label="Financial Unlocked" />
              ) : (
                <StatusBadge status="awaiting_review" label="Financial Locked" />
              )}
            </div>

            {lockedDocs.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-semibold text-[#0F172A]">
                  Stage-Restricted Financial Documents ({lockedDocs.length})
                </h3>
                <ul className="divide-y divide-[#E2E8F0] rounded border border-[#E2E8F0]">
                  {lockedDocs.map((d) => (
                    <li key={d.document_id} className="flex items-center justify-between px-3 py-2">
                      <span className="font-medium text-[#0F172A]">{d.original_filename}</span>
                      <span className="inline-flex items-center gap-1 text-[#B45309]">
                        <Lock className="h-3 w-3" aria-hidden="true" />
                        403 Locked
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {stages?.financial_stage_unlocked ? (
              <NoticeBanner tone="success" title="Financial Access Active">
                Technical responsiveness was confirmed by a human reviewer. Restricted bids can now be inspected and re-evaluated with financial totals enabled.
              </NoticeBanner>
            ) : (
              <form onSubmit={handleUnlock} className="space-y-3 border-t border-[#E2E8F0] pt-3">
                <p className="text-[#475569]">
                  Restricted financial bids remain inaccessible (`403 FINANCIAL_STAGE_LOCKED`) and are never prefetched or previewed until a human reviewer authorizes stage transition.
                </p>
                <label className="flex items-start gap-2 rounded border border-amber-200 bg-amber-50 p-2.5 text-amber-950">
                  <input
                    type="checkbox"
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    I confirm technical qualification and responsiveness review is complete and authorize opening financial bid submissions within this local workspace.
                  </span>
                </label>
                <div>
                  <label htmlFor="stage-unlock-notes" className="block font-medium text-[#0F172A]">
                    Authorization Reason / Committee Reference *
                  </label>
                  <textarea
                    id="stage-unlock-notes"
                    required
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Enter technical responsiveness verification reference..."
                    className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#172554] px-4 py-2 font-medium text-white hover:bg-[#1e3a8a] disabled:opacity-50"
                >
                  <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                  {submitting ? 'Authorizing & Parsing...' : 'Authorize & Unlock Financial Stage'}
                </button>
              </form>
            )}
          </div>
        </Card>

        <Card
          title="Tender-Specific Evaluation Sequence"
          subtitle="Extracted directly from tender evaluation clauses rather than hardcoded per category."
        >
          {tenderStages.length === 0 ? (
            <div className="flex items-start gap-2.5 text-xs text-[#64748B]">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                No custom multi-stage tender schedule has been extracted yet. Run Tender Intelligence to capture project-specific evaluation stages.
              </p>
            </div>
          ) : (
            <ol className="space-y-2.5 text-xs">
              {tenderStages.map((st) => (
                <li
                  key={`${st.stage_order}-${st.stage_name}`}
                  className="rounded border border-[#E2E8F0] p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#0F172A]">
                      Stage {st.stage_order}: {st.stage_name}
                    </span>
                    <StatusBadge status={st.gates_financial_access ? 'awaiting_review' : 'completed'} label={st.stage_type} />
                  </div>
                  {st.description && <p className="mt-1 text-[#475569]">{st.description}</p>}
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </div>
  );
}
