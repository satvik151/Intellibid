import React, { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { CheckCircle2, Plus, Search, Trash2 } from 'lucide-react';
import { tenderApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import {
  Card,
  EmptyState,
  ErrorBanner,
  ModalDialog,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

const CATEGORIES = [
  'financial',
  'technical',
  'experience',
  'documentation',
  'timeline',
  'scope',
  'commercial',
  'contractual',
  'other',
];

const OPERATORS = ['equal', 'minimum', 'maximum', 'range', 'required', 'semantic', 'manual_review'];
const CRITERION_TYPES = [
  'numeric',
  'text',
  'document_presence',
  'boolean',
  'date',
  'duration',
  'scope_requirement',
  'complex',
];

function getOriginLabel(crit) {
  if (crit.review_status === 'manual') return 'Human-Added';
  if (crit.review_status === 'modified') return 'Human-Corrected';
  if (crit.criterion_id?.startsWith('det_') || crit.condition_tree || crit.formula_spec) {
    return 'Deterministic Rule';
  }
  return 'AI-Extracted';
}

export function CriteriaReviewPage() {
  const { projectId } = useParams();
  const { bundle, loadProjectBundle, openEvidenceDrawer } = useWorkspace();
  const { documents = [], contractors = [], tenderAnalysis, stages, history } = bundle;

  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [mandatoryOnly, setMandatoryOnly] = useState(false);
  const [unreviewedOnly, setUnreviewedOnly] = useState(false);

  const [editModal, setEditModal] = useState({ open: false, criterion: null });
  const [manualModal, setManualModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const [manualForm, setManualForm] = useState({
    category: 'technical',
    title: '',
    description: '',
    mandatory: true,
    criterion_type: 'text',
    expected_value: '',
    expected_unit: '',
    comparison_operator: 'manual_review',
    user_notes: '',
  });

  const ts = tenderAnalysis?.tender_summary;
  const criteria = ts?.criteria || [];

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return criteria.filter((c) => {
      if (categoryFilter !== 'all' && c.category !== categoryFilter) return false;
      if (mandatoryOnly && !c.mandatory) return false;
      if (unreviewedOnly && !['draft'].includes(c.review_status)) return false;
      if (
        q &&
        !c.title.toLowerCase().includes(q) &&
        !c.description.toLowerCase().includes(q) &&
        !c.criterion_id.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [criteria, search, categoryFilter, mandatoryOnly, unreviewedOnly]);

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editModal.criterion || !tenderAnalysis) return;
    setSaving(true);
    setError(null);
    try {
      const c = editModal.criterion;
      await tenderApi.patchCriterion(tenderAnalysis.tender_analysis_id, c.criterion_id, {
        title: c.title,
        description: c.description,
        mandatory: c.mandatory,
        expected_value: c.expected_value || null,
        expected_unit: c.expected_unit || null,
        comparison_operator: c.comparison_operator || null,
        user_notes: c.user_notes || null,
      });
      setEditModal({ open: false, criterion: null });
      setNotice('Criterion updated cleanly. Re-approve before running evaluation if criteria changed.');
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  };

  const handleRemove = async (criterionId) => {
    if (!tenderAnalysis) return;
    setError(null);
    try {
      await tenderApi.patchCriterion(tenderAnalysis.tender_analysis_id, criterionId, {
        review_status: 'removed',
        user_notes: 'Deactivated by human reviewer',
      });
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    }
  };

  const handleAddManual = async (e) => {
    e.preventDefault();
    if (!tenderAnalysis) return;
    setSaving(true);
    setError(null);
    try {
      await tenderApi.addManualCriterion(tenderAnalysis.tender_analysis_id, {
        ...manualForm,
        expected_value: manualForm.expected_value.trim() || null,
        expected_unit: manualForm.expected_unit.trim() || null,
        user_notes: manualForm.user_notes.trim() || null,
      });
      setManualModal(false);
      setManualForm({
        category: 'technical',
        title: '',
        description: '',
        mandatory: true,
        criterion_type: 'text',
        expected_value: '',
        expected_unit: '',
        comparison_operator: 'manual_review',
        user_notes: '',
      });
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!tenderAnalysis) return;
    setApproving(true);
    setError(null);
    setNotice(null);
    try {
      await tenderApi.approve(tenderAnalysis.tender_analysis_id);
      setNotice('Criteria baseline approved and persisted. Contractor evaluation will evaluate against this approved criteria version.');
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setApproving(false);
    }
  };

  const latestRun = history?.evaluation_runs?.[0] || null;

  return (
    <div>
      <PageHeader
        title="Requirements Review & Approval Gate"
        subtitle="Human procurement reviewers must inspect, correct, and approve extracted criteria before contractor evaluation can start."
        actions={
          tenderAnalysis && (
            <>
              <button
                type="button"
                onClick={() => setManualModal(true)}
                className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add Manual Criterion
              </button>
              <button
                type="button"
                onClick={handleApprove}
                disabled={approving}
                className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#15803D] px-4 py-2 text-xs font-medium text-white hover:bg-emerald-800 disabled:opacity-60"
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                {approving ? 'Approving...' : `Approve Criteria (v${tenderAnalysis.criteria_version})`}
              </button>
            </>
          )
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

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && (
        <NoticeBanner tone="success" title="Requirements Review Persisted">
          {notice}
        </NoticeBanner>
      )}

      {!ts ? (
        <EmptyState
          title="No Tender Extraction to Review"
          description="Run Tender Intelligence first so extracted requirements and rule schedules appear here for human approval."
          action={
            <Link
              to={`/projects/${projectId}/tender`}
              className="focus-ring rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white"
            >
              Go to Tender Intelligence
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {ts.review_status === 'approved' ? (
            <NoticeBanner tone="success" title={`Approved Baseline Active (Version ${tenderAnalysis.criteria_version})`}>
              Contractor evaluations run against this persisted criteria version. Editing or adding criteria requires re-approval.
            </NoticeBanner>
          ) : (
            <NoticeBanner tone="warning" title="Approval Required Before Contractor Evaluation">
              Current criteria are in <strong>{ts.review_status}</strong> state. Inspect values and click <strong>Approve Criteria</strong> to unlock contractor evaluation.
            </NoticeBanner>
          )}

          <Card>
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <div className="relative min-w-[240px] flex-1">
                <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search criterion ID, title, or requirement..."
                  aria-label="Search criteria"
                  className="focus-ring w-full rounded border border-[#E2E8F0] py-1.5 pr-3 pl-8"
                />
              </div>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter criterion category"
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
              >
                <option value="all">All Categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={mandatoryOnly}
                  onChange={(e) => setMandatoryOnly(e.target.checked)}
                />
                Mandatory Only
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={unreviewedOnly}
                  onChange={(e) => setUnreviewedOnly(e.target.checked)}
                />
                Draft Only
              </label>
            </div>
          </Card>

          <Card title={`Criteria Table (${filtered.length} of ${criteria.length})`} bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">ID & Origin</th>
                    <th className="px-3 py-2.5">Category</th>
                    <th className="px-3 py-2.5">Requirement</th>
                    <th className="px-3 py-2.5">Expected</th>
                    <th className="px-3 py-2.5">Operator</th>
                    <th className="px-3 py-2.5">Mandatory</th>
                    <th className="px-3 py-2.5">State</th>
                    <th className="px-3 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {filtered.map((c) => (
                    <tr key={c.criterion_id} className={`align-top ${c.review_status === 'removed' ? 'opacity-50' : ''}`}>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <div className="font-mono text-[11px] text-[#0F172A]">{c.criterion_id}</div>
                        <div className="text-[10px] text-[#64748B]">{getOriginLabel(c)}</div>
                      </td>
                      <td className="px-3 py-2.5 capitalize">{c.category}</td>
                      <td className="max-w-md px-3 py-2.5">
                        <div className="font-semibold text-[#0F172A]">{c.title}</div>
                        <div className="mt-0.5 text-[#475569]">{c.description}</div>
                        {c.user_notes && (
                          <div className="mt-1 text-[11px] text-[#2563EB]">Note: {c.user_notes}</div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px]">
                        {c.expected_value || '—'} {c.expected_unit || ''}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px]">{c.comparison_operator || '—'}</td>
                      <td className="px-3 py-2.5">{c.mandatory ? 'Mandatory' : 'Optional'}</td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={c.review_status} />
                      </td>
                      <td className="px-3 py-2.5 text-right whitespace-nowrap">
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              openEvidenceDrawer({
                                title: `Criterion Source — ${c.title}`,
                                requirement: `${c.expected_value || ''} ${c.expected_unit || ''}`.trim(),
                                explanation: c.description,
                                status: c.review_status,
                                references: c.source_references || [],
                              })
                            }
                            className="focus-ring rounded border border-[#E2E8F0] px-2 py-1 text-[11px] text-[#2563EB] hover:bg-blue-50"
                          >
                            Source
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditModal({ open: true, criterion: { ...c } })}
                            className="focus-ring rounded border border-[#E2E8F0] px-2 py-1 text-[11px] hover:bg-slate-100"
                          >
                            Edit
                          </button>
                          {c.review_status !== 'removed' && (
                            <button
                              type="button"
                              onClick={() => handleRemove(c.criterion_id)}
                              title="Deactivate criterion"
                              className="focus-ring rounded border border-[#E2E8F0] p-1 text-[#B91C1C] hover:bg-red-50"
                            >
                              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      <ModalDialog
        open={editModal.open}
        title="Edit Criterion Requirement"
        onClose={() => setEditModal({ open: false, criterion: null })}
      >
        {editModal.criterion && (
          <form onSubmit={handleSaveEdit} className="space-y-3 text-xs">
            <div>
              <label className="block font-medium">Title</label>
              <input
                required
                value={editModal.criterion.title}
                onChange={(e) =>
                  setEditModal((prev) => ({
                    ...prev,
                    criterion: { ...prev.criterion, title: e.target.value },
                  }))
                }
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block font-medium">Description</label>
              <textarea
                required
                rows={3}
                value={editModal.criterion.description}
                onChange={(e) =>
                  setEditModal((prev) => ({
                    ...prev,
                    criterion: { ...prev.criterion, description: e.target.value },
                  }))
                }
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-1.5"
              />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block font-medium">Expected Value</label>
                <input
                  value={editModal.criterion.expected_value || ''}
                  onChange={(e) =>
                    setEditModal((prev) => ({
                      ...prev,
                      criterion: { ...prev.criterion, expected_value: e.target.value },
                    }))
                  }
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="block font-medium">Unit</label>
                <input
                  value={editModal.criterion.expected_unit || ''}
                  onChange={(e) =>
                    setEditModal((prev) => ({
                      ...prev,
                      criterion: { ...prev.criterion, expected_unit: e.target.value },
                    }))
                  }
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="block font-medium">Operator</label>
                <select
                  value={editModal.criterion.comparison_operator || 'manual_review'}
                  onChange={(e) =>
                    setEditModal((prev) => ({
                      ...prev,
                      criterion: { ...prev.criterion, comparison_operator: e.target.value },
                    }))
                  }
                  className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2 py-1.5"
                >
                  {OPERATORS.map((op) => (
                    <option key={op} value={op}>
                      {op}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="block font-medium">Reviewer Notes</label>
              <input
                value={editModal.criterion.user_notes || ''}
                onChange={(e) =>
                  setEditModal((prev) => ({
                    ...prev,
                    criterion: { ...prev.criterion, user_notes: e.target.value },
                  }))
                }
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-1.5"
              />
            </div>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={Boolean(editModal.criterion.mandatory)}
                onChange={(e) =>
                  setEditModal((prev) => ({
                    ...prev,
                    criterion: { ...prev.criterion, mandatory: e.target.checked },
                  }))
                }
              />
              Mandatory requirement
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditModal({ open: false, criterion: null })}
                className="focus-ring rounded border border-[#E2E8F0] px-3 py-1.5"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="focus-ring rounded bg-[#2563EB] px-4 py-1.5 font-medium text-white"
              >
                {saving ? 'Saving...' : 'Save Criterion'}
              </button>
            </div>
          </form>
        )}
      </ModalDialog>

      <ModalDialog open={manualModal} title="Add Manual Evaluation Criterion" onClose={() => setManualModal(false)}>
        <form onSubmit={handleAddManual} className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block font-medium">Category</label>
              <select
                value={manualForm.category}
                onChange={(e) => setManualForm((p) => ({ ...p, category: e.target.value }))}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium">Criterion Type</label>
              <select
                value={manualForm.criterion_type}
                onChange={(e) => setManualForm((p) => ({ ...p, criterion_type: e.target.value }))}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
              >
                {CRITERION_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block font-medium">Title *</label>
            <input
              required
              value={manualForm.title}
              onChange={(e) => setManualForm((p) => ({ ...p, title: e.target.value }))}
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-1.5"
            />
          </div>
          <div>
            <label className="block font-medium">Description *</label>
            <textarea
              required
              rows={3}
              value={manualForm.description}
              onChange={(e) => setManualForm((p) => ({ ...p, description: e.target.value }))}
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-1.5"
            />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <input
              placeholder="Expected value"
              value={manualForm.expected_value}
              onChange={(e) => setManualForm((p) => ({ ...p, expected_value: e.target.value }))}
              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1.5"
            />
            <input
              placeholder="Unit"
              value={manualForm.expected_unit}
              onChange={(e) => setManualForm((p) => ({ ...p, expected_unit: e.target.value }))}
              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1.5"
            />
            <select
              value={manualForm.comparison_operator}
              onChange={(e) => setManualForm((p) => ({ ...p, comparison_operator: e.target.value }))}
              className="focus-ring rounded border border-[#E2E8F0] bg-white px-2 py-1.5"
            >
              {OPERATORS.map((op) => (
                <option key={op} value={op}>
                  {op}
                </option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setManualModal(false)}
              className="focus-ring rounded border border-[#E2E8F0] px-3 py-1.5"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="focus-ring rounded bg-[#2563EB] px-4 py-1.5 font-medium text-white"
            >
              {saving ? 'Adding...' : 'Add Criterion'}
            </button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
