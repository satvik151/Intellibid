import React, { useEffect, useState } from 'react';
import { ExternalLink, FileSpreadsheet, FileText, Lock, X } from 'lucide-react';
import { documentsApi, evaluationApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { ErrorBanner, NoticeBanner, StatusBadge } from '../ui/Primitives';

const FINDING_STATUSES = [
  'Meets Requirement',
  'Deviation',
  'Insufficient Evidence',
  'Unavailable',
  'Not Applicable',
  'Requires Review',
];

export function EvidenceDrawer() {
  const {
    activeProjectId,
    bundle,
    evidenceDrawer,
    closeEvidenceDrawer,
    loadProjectBundle,
  } = useWorkspace();

  const [overrideStatus, setOverrideStatus] = useState('');
  const [requiresReview, setRequiresReview] = useState(false);
  const [reviewerNotes, setReviewerNotes] = useState('');
  const [clarification, setClarification] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (evidenceDrawer.open) {
      setOverrideStatus(evidenceDrawer.finding?.status || '');
      setRequiresReview(Boolean(evidenceDrawer.finding?.requires_human_review));
      setClarification(evidenceDrawer.finding?.clarification_question || '');
      setReviewerNotes('');
      setSaveMsg(null);
      setError(null);
    }
  }, [evidenceDrawer.open, evidenceDrawer.finding]);

  useEffect(() => {
    if (!evidenceDrawer.open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') closeEvidenceDrawer();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [evidenceDrawer.open, closeEvidenceDrawer]);

  if (!evidenceDrawer.open) return null;

  const docMap = Object.fromEntries(
    (bundle.documents || []).map((d) => [d.document_id, d])
  );
  const finUnlocked = Boolean(bundle.stages?.financial_stage_unlocked);

  const handleOpenSource = async (ref) => {
    setError(null);
    try {
      const { blob } = await documentsApi.downloadContent(ref.document_id);
      const url = URL.createObjectURL(blob);
      const targetUrl = ref.page_no ? `${url}#page=${ref.page_no}` : url;
      window.open(targetUrl, '_blank', 'noopener,noreferrer');
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (err) {
      setError(err);
    }
  };

  const handleSaveReview = async (e) => {
    e.preventDefault();
    if (!evidenceDrawer.finding) return;
    if (
      overrideStatus &&
      overrideStatus !== evidenceDrawer.finding.status &&
      !reviewerNotes.trim()
    ) {
      setError('A clear reviewer reason is required when overriding a finding status.');
      return;
    }
    setSaving(true);
    setError(null);
    setSaveMsg(null);
    try {
      const resp = await evaluationApi.reviewFinding(evidenceDrawer.finding.finding_id, {
        status: overrideStatus || null,
        requires_human_review: requiresReview,
        reviewer_notes: reviewerNotes.trim() || null,
        clarification_question: clarification.trim() || null,
      });
      setSaveMsg(`Review persisted (${resp.status}).`);
      if (activeProjectId) {
        await loadProjectBundle(activeProjectId, {
          preferredAnalysisId: bundle.selectedAnalysisId,
        });
      }
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 no-print"
      role="dialog"
      aria-modal="true"
      aria-label="Evidence and Human Review Drawer"
    >
      <div className="flex h-full w-full max-w-xl flex-col border-l border-[#E2E8F0] bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-[#E2E8F0] bg-[#14233D] px-5 py-4 text-white">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
              Evidence Explorer & Audit Drawer
            </div>
            <h2 className="mt-0.5 text-sm font-semibold">{evidenceDrawer.title}</h2>
          </div>
          <button
            type="button"
            onClick={closeEvidenceDrawer}
            aria-label="Close evidence drawer"
            className="focus-ring rounded p-1 text-slate-300 hover:bg-white/10 hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
          {saveMsg && (
            <NoticeBanner tone="success" title="Human Review Saved">
              {saveMsg}
            </NoticeBanner>
          )}

          <div className="rounded-md border border-[#E2E8F0] bg-slate-50 p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              {evidenceDrawer.status && <StatusBadge status={evidenceDrawer.status} />}
              {evidenceDrawer.finding && (
                <span className="font-mono text-[11px] text-[#7C3AED]">
                  Confidence:{' '}
                  {evidenceDrawer.finding.confidence === null ||
                  evidenceDrawer.finding.confidence === undefined
                    ? 'Uncalibrated (null)'
                    : `${(evidenceDrawer.finding.confidence * 100).toFixed(0)}%`}
                </span>
              )}
            </div>
            {evidenceDrawer.requirement && (
              <div>
                <span className="font-semibold text-[#0F172A]">Requirement / Expected: </span>
                <span className="text-[#334155]">{evidenceDrawer.requirement}</span>
              </div>
            )}
            {evidenceDrawer.observedValue !== null &&
              evidenceDrawer.observedValue !== undefined && (
                <div>
                  <span className="font-semibold text-[#0F172A]">Observed Value: </span>
                  <span className="font-mono text-[#0F172A]">
                    {String(evidenceDrawer.observedValue)}
                  </span>
                </div>
              )}
            {evidenceDrawer.explanation && (
              <div>
                <span className="font-semibold text-[#0F172A]">Reasoning: </span>
                <span className="text-[#334155]">{evidenceDrawer.explanation}</span>
              </div>
            )}
            {evidenceDrawer.flags?.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {evidenceDrawer.flags.map((flg) => (
                  <span
                    key={flg}
                    className="rounded border border-[#E2E8F0] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#475569]"
                  >
                    {flg}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
              Source References ({evidenceDrawer.references?.length || 0})
            </h3>
            {!evidenceDrawer.references?.length ? (
              <div className="rounded border border-dashed border-[#CBD5E1] p-4 text-[#64748B]">
                No direct source excerpt was verified for this item.
              </div>
            ) : (
              <div className="space-y-2.5">
                {evidenceDrawer.references.map((ref, idx) => {
                  const docMeta = docMap[ref.document_id];
                  const isLocked = docMeta?.stage_restricted && !finUnlocked;
                  const isSpreadsheet = Boolean(ref.sheet_name);

                  return (
                    <div
                      key={`${ref.document_id}-${idx}`}
                      className="rounded-md border border-[#E2E8F0] bg-white p-3 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 font-semibold text-[#0F172A]">
                          {isSpreadsheet ? (
                            <FileSpreadsheet className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          ) : (
                            <FileText className="h-3.5 w-3.5 text-[#2563EB]" aria-hidden="true" />
                          )}
                          <span>{ref.filename}</span>
                        </div>
                        {isLocked ? (
                          <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-[#B45309]">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            Financial Lock Active
                          </span>
                        ) : (
                          ref.document_id && (
                            <button
                              type="button"
                              onClick={() => handleOpenSource(ref)}
                              className="focus-ring inline-flex items-center gap-1 rounded border border-[#E2E8F0] px-2 py-0.5 text-[11px] font-medium text-[#2563EB] hover:bg-blue-50"
                            >
                              <ExternalLink className="h-3 w-3" aria-hidden="true" />
                              {ref.page_no ? `Open PDF (Page ${ref.page_no})` : 'Download Source'}
                            </button>
                          )
                        )}
                      </div>

                      <div className="flex flex-wrap gap-3 font-mono text-[11px] text-[#64748B]">
                        {ref.page_no && <span>PDF Page: {ref.page_no}</span>}
                        {ref.sheet_name && <span>Worksheet: {ref.sheet_name}</span>}
                        {ref.row_start && (
                          <span>
                            Row: {ref.row_start}
                            {ref.row_end && ref.row_end !== ref.row_start ? `–${ref.row_end}` : ''}
                          </span>
                        )}
                        {ref.column_letter && <span>Col: {ref.column_letter}</span>}
                        {ref.cell_ref && <span>Cell: {ref.cell_ref}</span>}
                        {ref.header_role && <span>Role: {ref.header_role}</span>}
                      </div>

                      {ref.source_text && (
                        <blockquote className="rounded border-l-2 border-[#2563EB] bg-slate-50 px-3 py-2 text-[#0F172A] whitespace-pre-wrap">
                          {ref.source_text}
                        </blockquote>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {evidenceDrawer.finding && (
            <form
              onSubmit={handleSaveReview}
              className="rounded-md border border-[#E2E8F0] bg-slate-50 p-4 space-y-3"
            >
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#172554]">
                Human Reviewer Override & Audit Notes
              </h3>
              <div>
                <label className="block font-medium text-[#0F172A]">Override Status</label>
                <select
                  value={overrideStatus}
                  onChange={(e) => setOverrideStatus(e.target.value)}
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
                >
                  {FINDING_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-[#0F172A]">
                  Reviewer Reason / Justification *
                </label>
                <textarea
                  rows={2}
                  value={reviewerNotes}
                  onChange={(e) => setReviewerNotes(e.target.value)}
                  placeholder="Required for status overrides; appended to finding audit trail without deleting original context."
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="block font-medium text-[#0F172A]">
                  Clarification Question (Optional)
                </label>
                <input
                  type="text"
                  value={clarification}
                  onChange={(e) => setClarification(e.target.value)}
                  placeholder="Optional question for contractor clarification"
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
                />
              </div>
              <label className="flex items-center gap-2 font-medium text-[#0F172A]">
                <input
                  type="checkbox"
                  checked={requiresReview}
                  onChange={(e) => setRequiresReview(e.target.checked)}
                />
                Keep flagged for further human committee review
              </label>
              <button
                type="submit"
                disabled={saving}
                className="focus-ring w-full rounded bg-[#172554] px-4 py-2 font-medium text-white hover:bg-[#1e3a8a] disabled:opacity-60"
              >
                {saving ? 'Persisting Review...' : 'Save Human Review Decision'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
