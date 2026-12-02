import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertTriangle, ArrowRight, Play } from 'lucide-react';
import { tenderApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import { ConditionTree } from '../../components/evaluation/ConditionTree';
import { FormulaPanel } from '../../components/evaluation/FormulaPanel';
import {
  Card,
  EmptyState,
  ErrorBanner,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatMoney } from '../../utils/formatters';

export function TenderIntelligencePage() {
  const { projectId } = useParams();
  const { bundle, loadProjectBundle, openEvidenceDrawer } = useWorkspace();
  const { project, documents = [], contractors = [], tenderAnalysis, stages, history } = bundle;

  const [activeTab, setActiveTab] = useState('summary');
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const [conflictDrafts, setConflictDrafts] = useState({});
  const [savingConflictId, setSavingConflictId] = useState(null);

  const handleAnalyze = async () => {
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      await tenderApi.analyze(projectId);
      setNotice(
        'Tender extraction & deterministic procurement rule analysis completed. Review conflicts and criteria before approving.'
      );
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setRunning(false);
    }
  };

  const handleConflictSubmit = async (conflictId, resolutionStatus) => {
    if (!tenderAnalysis) return;
    const draft = conflictDrafts[conflictId] || {};
    setSavingConflictId(conflictId);
    setError(null);
    try {
      await tenderApi.reviewConflict(tenderAnalysis.tender_analysis_id, conflictId, {
        resolution_status: resolutionStatus,
        selected_value: draft.selectedValue || null,
        reviewer_notes: draft.notes || null,
      });
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setSavingConflictId(null);
    }
  };

  const ts = tenderAnalysis?.tender_summary;
  const openConflicts = (ts?.tender_conflicts || []).filter(
    (c) => c.resolution_status !== 'resolved'
  );
  const hasBudgetConflict = openConflicts.some((c) =>
    String(c.topic || '').toLowerCase().includes('budget')
  );
  const hasDateConflict = openConflicts.some((c) =>
    String(c.topic || '').toLowerCase().includes('date')
  );
  const currency = ts?.currency || project?.currency || 'INR';
  const latestRun = history?.evaluation_runs?.[0] || null;

  const tabs = [
    { id: 'summary', label: 'Summary' },
    { id: 'conflicts', label: `Conflicts (${ts?.tender_conflicts?.length || 0})` },
    { id: 'requirements', label: `Criteria (${ts?.criteria?.length || 0})` },
    { id: 'equipment', label: `Equipment (${ts?.equipment_requirements?.length || 0})` },
    { id: 'personnel', label: `Personnel (${ts?.personnel_requirements?.length || 0})` },
    { id: 'formulas', label: `Formulas (${ts?.formulas?.length || 0})` },
    { id: 'stages', label: `Stages & Pricing (${(ts?.evaluation_stages?.length || 0) + (ts?.pricing_rules?.length || 0)})` },
  ];

  return (
    <div>
      <PageHeader
        title="Tender Intelligence & Procurement Rules"
        subtitle="AI-assisted criterion extraction merged with deterministic conflict, formula, stage, and annexure parsers."
        actions={
          <>
            <button
              type="button"
              onClick={handleAnalyze}
              disabled={running}
              className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {running ? 'Analyzing Tender (Ollama)...' : tenderAnalysis ? 'Re-Run Tender Analysis' : 'Analyze Tender'}
            </button>
            {tenderAnalysis && (
              <Link
                to={`/projects/${projectId}/criteria`}
                className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#172554] hover:bg-slate-50"
              >
                Review & Approve Criteria
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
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

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && (
        <NoticeBanner tone="success" title="Tender Analysis Complete">
          {notice}
        </NoticeBanner>
      )}

      {!ts ? (
        <EmptyState
          title="Tender Intelligence Has Not Been Run"
          description="Upload at least one tender PDF (or tender BOQ) in Documents, then click Analyze Tender to extract project metadata, eligibility rules, equipment, personnel, conflicts, and formulas."
          action={
            documents.some((d) => d.document_type === 'tender' || d.document_type === 'boq') ? (
              <button
                type="button"
                onClick={handleAnalyze}
                disabled={running}
                className="focus-ring rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white"
              >
                {running ? 'Analyzing Tender...' : 'Analyze Tender Now'}
              </button>
            ) : (
              <Link
                to={`/projects/${projectId}/documents`}
                className="focus-ring rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white"
              >
                Upload Tender Documents
              </Link>
            )
          }
        />
      ) : (
        <div className="space-y-4">
          {openConflicts.length > 0 && (
            <NoticeBanner tone="warning" title={`${openConflicts.length} Unresolved Tender Inconsistencies`}>
              Critical fields with unresolved cross-chapter discrepancies display{' '}
              <strong>Requires Review</strong> instead of selecting an arbitrary figure.{' '}
              <button
                type="button"
                onClick={() => setActiveTab('conflicts')}
                className="underline font-semibold"
              >
                Inspect & Resolve Conflicts
              </button>
            </NoticeBanner>
          )}

          <div className="flex flex-wrap gap-1 border-b border-[#E2E8F0] pb-2">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`focus-ring rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  activeTab === tab.id
                    ? 'bg-[#172554] text-white'
                    : 'bg-white text-[#475569] border border-[#E2E8F0] hover:bg-slate-50'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {activeTab === 'summary' && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card title="Tender Metadata" subtitle={`Model: ${tenderAnalysis.model_metadata?.model || 'Local Ollama'} · Version ${tenderAnalysis.criteria_version}`}>
                <dl className="grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-2">
                  <div>
                    <dt className="text-[#64748B]">Tender Title</dt>
                    <dd className="mt-0.5 font-medium">{ts.project_title || 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Tender Reference</dt>
                    <dd className="mt-0.5 font-medium">{ts.tender_reference || 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Issuing Authority</dt>
                    <dd className="mt-0.5 font-medium">{ts.issuing_authority || 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Location</dt>
                    <dd className="mt-0.5 font-medium">{ts.project_location || 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Estimated Project Value</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums">
                      {hasBudgetConflict ? (
                        <StatusBadge status="Requires Review" label="Requires Review (Conflict)" />
                      ) : (
                        formatMoney(ts.estimated_budget, currency)
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Bid Submission Deadline</dt>
                    <dd className="mt-0.5 font-medium">
                      {hasDateConflict ? (
                        <StatusBadge status="Requires Review" label="Requires Review (Conflict)" />
                      ) : (
                        ts.bid_submission_deadline || 'Unavailable'
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Completion Duration</dt>
                    <dd className="mt-0.5 font-medium">
                      {ts.completion_duration !== null && ts.completion_duration !== undefined
                        ? `${ts.completion_duration} ${ts.completion_duration_unit || ''}`
                        : 'Unavailable'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#64748B]">Evaluation Method</dt>
                    <dd className="mt-0.5 font-medium">{ts.evaluation_method || 'Unavailable'}</dd>
                  </div>
                </dl>
              </Card>

              <Card title="Domain Summaries & Warnings">
                <div className="space-y-2.5 text-xs">
                  <div>
                    <span className="font-semibold text-[#0F172A]">Project Description: </span>
                    <span className="text-[#475569]">{ts.project_description || 'Unavailable'}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#0F172A]">Eligibility Summary: </span>
                    <span className="text-[#475569]">{ts.eligibility_summary || 'Unavailable'}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#0F172A]">Technical Summary: </span>
                    <span className="text-[#475569]">{ts.technical_summary || 'Unavailable'}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#0F172A]">Commercial / Contractual: </span>
                    <span className="text-[#475569]">
                      {[ts.commercial_summary, ts.contractual_summary].filter(Boolean).join(' ') || 'Unavailable'}
                    </span>
                  </div>
                  {ts.warnings?.length > 0 && (
                    <div className="rounded border border-amber-200 bg-amber-50 p-2.5 text-[#B45309]">
                      <div className="font-semibold">Extraction Notices ({ts.warnings.length})</div>
                      <ul className="mt-1 list-disc pl-4 space-y-0.5">
                        {ts.warnings.slice(0, 8).map((w, i) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </Card>
            </div>
          )}

          {activeTab === 'conflicts' && (
            <Card
              title="Tender Inconsistency Review Workspace"
              subtitle="Persist human resolution choices across conflicting tender clauses into PostgreSQL."
            >
              {!ts.tender_conflicts?.length ? (
                <p className="text-xs text-[#64748B]">No cross-clause conflicts were detected in this tender.</p>
              ) : (
                <div className="space-y-4 text-xs">
                  {ts.tender_conflicts.map((conf) => {
                    const draft = conflictDrafts[conf.conflict_id] || {
                      selectedValue: conf.values?.[0] || '',
                      notes: '',
                    };
                    return (
                      <div
                        key={conf.conflict_id}
                        className="rounded-md border border-[#E2E8F0] bg-slate-50/70 p-4 space-y-3"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex items-center gap-2">
                              <AlertTriangle className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
                              <span className="font-semibold text-[#0F172A]">{conf.topic}</span>
                              <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px]">
                                {conf.classification}
                              </span>
                            </div>
                            <p className="mt-1 text-[#475569]">{conf.description}</p>
                          </div>
                          <StatusBadge status={conf.resolution_status} />
                        </div>

                        {conf.values?.length > 0 && (
                          <div>
                            <div className="mb-1 font-medium text-[#0F172A]">Candidate Values Observed:</div>
                            <div className="flex flex-wrap gap-2">
                              {conf.values.map((val, valIdx) => (
                                <label
                                  key={`${val}-${valIdx}`}
                                  className={`flex items-center gap-1.5 rounded border px-2.5 py-1 cursor-pointer ${
                                    draft.selectedValue === val
                                      ? 'border-[#2563EB] bg-blue-50 text-[#172554]'
                                      : 'border-[#E2E8F0] bg-white'
                                  }`}
                                >
                                  <input
                                    type="radio"
                                    name={`conf-${conf.conflict_id}`}
                                    checked={draft.selectedValue === val}
                                    onChange={() =>
                                      setConflictDrafts((prev) => ({
                                        ...prev,
                                        [conf.conflict_id]: { ...draft, selectedValue: val },
                                      }))
                                    }
                                  />
                                  <span className="font-mono font-medium">
                                    {conf.topic.includes('budget') ? formatMoney(val, currency) : val}
                                  </span>
                                </label>
                              ))}
                            </div>
                          </div>
                        )}

                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            type="text"
                            value={draft.notes}
                            onChange={(e) =>
                              setConflictDrafts((prev) => ({
                                ...prev,
                                [conf.conflict_id]: { ...draft, notes: e.target.value },
                              }))
                            }
                            placeholder="Reason for selecting value or marking unresolved..."
                            className="focus-ring min-w-[260px] flex-1 rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
                          />
                          <button
                            type="button"
                            disabled={savingConflictId === conf.conflict_id}
                            onClick={() => handleConflictSubmit(conf.conflict_id, 'resolved')}
                            className="focus-ring rounded bg-[#15803D] px-3 py-1.5 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                          >
                            Resolve with Selected
                          </button>
                          <button
                            type="button"
                            disabled={savingConflictId === conf.conflict_id}
                            onClick={() => handleConflictSubmit(conf.conflict_id, 'open')}
                            className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 font-medium text-[#B45309] hover:bg-amber-50"
                          >
                            Mark Unresolved
                          </button>
                          {conf.source_references?.length > 0 && (
                            <button
                              type="button"
                              onClick={() =>
                                openEvidenceDrawer({
                                  title: `Conflict Sources — ${conf.topic}`,
                                  explanation: conf.description,
                                  status: conf.resolution_status,
                                  references: conf.source_references,
                                })
                              }
                              className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 font-medium text-[#2563EB] hover:bg-blue-50"
                            >
                              Inspect Sources ({conf.source_references.length})
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>
          )}

          {activeTab === 'requirements' && (
            <Card
              title="Extracted Criteria & Conditional Eligibility Trees"
              subtitle="Inspect structured requirements and nested AND/OR eligibility conditions."
              actions={
                <Link
                  to={`/projects/${projectId}/criteria`}
                  className="focus-ring rounded bg-[#2563EB] px-3 py-1.5 text-xs font-medium text-white"
                >
                  Open Full Review Workspace
                </Link>
              }
            >
              <div className="space-y-3 text-xs">
                {(ts.criteria || []).map((crit) => (
                  <div key={crit.criterion_id} className="rounded border border-[#E2E8F0] p-3 space-y-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-[11px] text-[#64748B]">{crit.criterion_id}</span>
                        <h3 className="text-sm font-semibold text-[#0F172A]">{crit.title}</h3>
                        <p className="mt-0.5 text-[#475569]">{crit.description}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={crit.category} label={crit.category} />
                        <StatusBadge status={crit.review_status} />
                      </div>
                    </div>
                    {crit.condition_tree && (
                      <ConditionTree
                        node={crit.condition_tree}
                        onInspectEvidence={openEvidenceDrawer}
                      />
                    )}
                  </div>
                ))}
              </div>
            </Card>
          )}

          {activeTab === 'equipment' && (
            <Card title={`Equipment Schedule Requirements (${ts.equipment_requirements?.length || 0})`} bodyClassName="p-0">
              {!ts.equipment_requirements?.length ? (
                <p className="p-4 text-xs text-[#64748B]">No structured equipment schedule extracted.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Equipment Type</th>
                        <th className="px-4 py-2.5 text-right">Min Qty</th>
                        <th className="px-4 py-2.5">Min Capacity</th>
                        <th className="px-4 py-2.5">Max Age (Yrs)</th>
                        <th className="px-4 py-2.5">Ownership / Condition</th>
                        <th className="px-4 py-2.5">Source</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {ts.equipment_requirements.map((eq, idx) => (
                        <tr key={`${eq.name}-${idx}`}>
                          <td className="px-4 py-2.5 font-medium text-[#0F172A]">{eq.name}</td>
                          <td className="px-4 py-2.5 text-right tabular-nums">{eq.min_quantity ?? 'Unavailable'}</td>
                          <td className="px-4 py-2.5">{eq.min_capacity || 'Unavailable'}</td>
                          <td className="px-4 py-2.5 tabular-nums">{eq.max_age_years ?? 'Unavailable'}</td>
                          <td className="px-4 py-2.5 text-[#475569]">{eq.ownership_condition || 'Unspecified'}</td>
                          <td className="px-4 py-2.5">
                            {eq.source_references?.length > 0 ? (
                              <button
                                type="button"
                                onClick={() =>
                                  openEvidenceDrawer({
                                    title: `Equipment Requirement — ${eq.name}`,
                                    requirement: `${eq.min_quantity ?? '?'} units`,
                                    references: eq.source_references,
                                  })
                                }
                                className="text-[#2563EB] hover:underline"
                              >
                                Page {eq.source_references[0].page_no || '?'}
                              </button>
                            ) : (
                              'Unavailable'
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          )}

          {activeTab === 'personnel' && (
            <Card title={`Key Personnel Schedule Requirements (${ts.personnel_requirements?.length || 0})`} bodyClassName="p-0">
              {!ts.personnel_requirements?.length ? (
                <p className="p-4 text-xs text-[#64748B]">No structured personnel schedule extracted.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Role / Position</th>
                        <th className="px-4 py-2.5 text-right">Required Count</th>
                        <th className="px-4 py-2.5">Min Experience (Yrs)</th>
                        <th className="px-4 py-2.5">Education / Alternatives</th>
                        <th className="px-4 py-2.5">Source</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {ts.personnel_requirements.map((p, idx) => (
                        <tr key={`${p.role}-${idx}`}>
                          <td className="px-4 py-2.5 font-medium text-[#0F172A]">{p.role}</td>
                          <td className="px-4 py-2.5 text-right tabular-nums">{p.required_count ?? 'Unavailable'}</td>
                          <td className="px-4 py-2.5 tabular-nums">{p.min_years_experience ?? 'Unavailable'}</td>
                          <td className="px-4 py-2.5 text-[#475569]">
                            {p.education || 'Unspecified'}
                            {p.alternative_qualifications?.length > 0 &&
                              ` (Alt: ${p.alternative_qualifications.join('; ')})`}
                          </td>
                          <td className="px-4 py-2.5">
                            {p.source_references?.length > 0 ? (
                              <button
                                type="button"
                                onClick={() =>
                                  openEvidenceDrawer({
                                    title: `Personnel Requirement — ${p.role}`,
                                    requirement: `${p.required_count ?? '?'} person(s)`,
                                    references: p.source_references,
                                  })
                                }
                                className="text-[#2563EB] hover:underline"
                              >
                                Page {p.source_references[0].page_no || '?'}
                              </button>
                            ) : (
                              'Unavailable'
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          )}

          {activeTab === 'formulas' && (
            <FormulaPanel
              formulas={ts.formulas || []}
              currency={currency}
              onInspectEvidence={openEvidenceDrawer}
            />
          )}

          {activeTab === 'stages' && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card title="Tender Evaluation Stages">
                {!ts.evaluation_stages?.length ? (
                  <p className="text-xs text-[#64748B]">No explicit multi-stage sequence extracted.</p>
                ) : (
                  <ol className="space-y-2 text-xs">
                    {ts.evaluation_stages.map((st) => (
                      <li key={`${st.stage_order}-${st.stage_name}`} className="rounded border border-[#E2E8F0] p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#0F172A]">
                            {st.stage_order}. {st.stage_name}
                          </span>
                          {st.gates_financial_access && (
                            <StatusBadge status="awaiting_review" label="Gates Financial Stage" />
                          )}
                        </div>
                        {st.description && <p className="mt-1 text-[#475569]">{st.description}</p>}
                      </li>
                    ))}
                  </ol>
                )}
              </Card>

              <Card title="Tender BOQ Pricing Rules">
                {!ts.pricing_rules?.length ? (
                  <p className="text-xs text-[#64748B]">No special BOQ pricing clauses detected.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {ts.pricing_rules.map((pr) => (
                      <li key={pr.rule_id} className="rounded border border-[#E2E8F0] p-2.5">
                        <div className="font-mono text-[11px] font-semibold text-[#172554]">
                          {pr.rule_type}
                        </div>
                        <p className="mt-1 text-[#475569]">{pr.description}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
