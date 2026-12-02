import React, { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useWorkspace } from '../../context/WorkspaceContext';
import { ConditionTree } from '../../components/evaluation/ConditionTree';
import { FormulaPanel } from '../../components/evaluation/FormulaPanel';
import { StackedStatusChart } from '../../components/charts/StackedStatusChart';
import {
  Card,
  EmptyState,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatMoney } from '../../utils/formatters';

export function EligibilityDocsPage() {
  const { projectId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { bundle, loadProjectBundle, openEvidenceDrawer } = useWorkspace();
  const { project, analysisResult } = bundle;

  const contractorEvals = analysisResult?.contractor_evaluations || [];
  const selectedCid =
    searchParams.get('contractorId') || contractorEvals[0]?.contractor_id || '';
  const selectedEval =
    contractorEvals.find((ev) => ev.contractor_id === selectedCid) || null;
  const [tab, setTab] = useState('docs');

  const currency = analysisResult?.tender_summary?.currency || project?.currency || 'INR';
  const criteria = analysisResult?.tender_summary?.criteria || [];
  const complexCriteria = criteria.filter((c) => c.condition_tree);

  const docFindings = (selectedEval?.criterion_findings || []).filter(
    (f) => f.category === 'documentation'
  );
  const expFindings = (selectedEval?.criterion_findings || []).filter(
    (f) => f.category === 'experience' || f.category === 'financial'
  );
  const profile = selectedEval?.contractor_profile;

  return (
    <div>
      <PageHeader
        title="Eligibility, Documentation, Experience & Resources"
        subtitle="Audit conditional eligibility trees, safe formula inputs, documentation presence, and Annexure equipment/personnel schedules."
        actions={
          contractorEvals.length > 0 && (
            <select
              aria-label="Select contractor"
              value={selectedCid}
              onChange={(e) => setSearchParams({ contractorId: e.target.value })}
              className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium"
            >
              {contractorEvals.map((ev) => (
                <option key={ev.contractor_id} value={ev.contractor_id}>
                  {ev.contractor_profile?.contractor_name || ev.contractor_id}
                </option>
              ))}
            </select>
          )
        }
      />

      {!selectedEval ? (
        <EmptyState
          title="No Contractor Evaluation Selected"
          description="Execute an evaluation run to inspect documentation compliance, experience records, formula calculations, and equipment/personnel checks."
        />
      ) : (
        <div className="space-y-4">
          <StackedStatusChart
            title="Resource & Documentation Readiness Comparison"
            subtitle="Equipment, key personnel, and mandatory documentation outcomes per contractor"
            data={contractorEvals.map((ev) => {
              const allF = [
                ...(ev.equipment_findings || []),
                ...(ev.personnel_findings || []),
                ...(ev.criterion_findings || []).filter((f) => f.category === 'documentation'),
              ];
              return {
                name: ev.contractor_profile?.contractor_name || ev.contractor_id,
                meets: allF.filter((f) => f.status === 'Meets Requirement').length,
                deviation: allF.filter((f) => f.status === 'Deviation').length,
                insufficient: allF.filter(
                  (f) => f.status === 'Insufficient Evidence' || f.status === 'Unavailable'
                ).length,
              };
            })}
            series={[
              { key: 'meets', label: 'Compliant', color: '#15803D' },
              { key: 'deviation', label: 'Shortfall / Deviation', color: '#B91C1C' },
              { key: 'insufficient', label: 'Missing / Unresolved', color: '#7C3AED' },
            ]}
          />
          <div className="flex flex-wrap gap-1 border-b border-[#E2E8F0] pb-2">
            {[
              { id: 'docs', label: `Documentation (${docFindings.length})` },
              { id: 'experience', label: `Experience & Trees (${expFindings.length})` },
              { id: 'formulas', label: `Formulas (${analysisResult.tender_summary.formulas?.length || 0})` },
              { id: 'equipment', label: `Equipment Findings (${selectedEval.equipment_findings?.length || 0})` },
              { id: 'personnel', label: `Personnel Findings (${selectedEval.personnel_findings?.length || 0})` },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`focus-ring rounded px-3 py-1.5 text-xs font-medium ${
                  tab === t.id
                    ? 'bg-[#172554] text-white'
                    : 'border border-[#E2E8F0] bg-white text-[#475569]'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === 'docs' && (
            <div className="space-y-4">
              <Card title="Submitted Documents Declared in Proposal">
                {profile?.supplied_documents?.length ? (
                  <div className="flex flex-wrap gap-1.5 text-xs">
                    {profile.supplied_documents.map((docName, idx) => (
                      <span
                        key={`${docName}-${idx}`}
                        className="rounded border border-[#E2E8F0] bg-slate-50 px-2.5 py-1 font-medium text-[#0F172A]"
                      >
                        {docName}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#64748B]">No submitted document list extracted for this contractor.</p>
                )}
                <p className="mt-2 text-[11px] text-[#64748B]">
                  Note: Presence of a submitted certificate indicates documentary citation only; IntelliBid does not independently certify external document authenticity.
                </p>
              </Card>

              <Card title="Required Document Verification Matrix" bodyClassName="p-0">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Required Document Criterion</th>
                        <th className="px-4 py-2.5">Expected</th>
                        <th className="px-4 py-2.5">Observed</th>
                        <th className="px-4 py-2.5">State</th>
                        <th className="px-4 py-2.5 text-right">Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {docFindings.map((f) => (
                        <tr key={f.finding_id}>
                          <td className="px-4 py-2.5 font-medium">{f.reason}</td>
                          <td className="px-4 py-2.5">{f.expected_value || 'Required'}</td>
                          <td className="px-4 py-2.5">{f.observed_value || 'Not Located'}</td>
                          <td className="px-4 py-2.5">
                            <StatusBadge status={f.status} />
                          </td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                openEvidenceDrawer({
                                  title: `Documentation — ${f.criterion_id}`,
                                  requirement: f.expected_value,
                                  observedValue: f.observed_value,
                                  status: f.status,
                                  explanation: f.reason,
                                  flags: f.rule_flags || [],
                                  references: f.evidence || [],
                                  finding: f,
                                })
                              }
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}

          {tab === 'experience' && (
            <div className="space-y-4">
              <Card title="Declared Experience, Turnover & Similar Projects">
                <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                  <div>
                    <div className="text-[#64748B]">Annual Turnover</div>
                    <div className="mt-0.5 font-mono font-semibold">
                      {formatMoney(profile?.annual_turnover, profile?.currency || currency)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[#64748B]">Years of Experience</div>
                    <div className="mt-0.5 font-semibold">
                      {profile?.years_of_experience ?? 'Unavailable'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[#64748B]">Similar Projects Listed</div>
                    <div className="mt-0.5 font-semibold tabular-nums">
                      {profile?.similar_projects?.length || 0}
                    </div>
                  </div>
                </div>
                {profile?.similar_projects?.length > 0 && (
                  <ul className="mt-3 divide-y divide-[#E2E8F0] border-t border-[#E2E8F0] text-xs">
                    {profile.similar_projects.map((sp, i) => (
                      <li key={i} className="py-2">
                        {JSON.stringify(sp)}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              {complexCriteria.length > 0 && (
                <Card title="Structured Conditional Eligibility Trees">
                  <div className="space-y-4">
                    {complexCriteria.map((crit) => {
                      const matchingFinding = selectedEval.criterion_findings?.find(
                        (cf) => cf.criterion_id === crit.criterion_id
                      );
                      return (
                        <div key={crit.criterion_id} className="space-y-2 border-b border-[#E2E8F0] pb-3 last:border-none">
                          <div className="text-xs font-semibold text-[#0F172A]">{crit.title}</div>
                          <ConditionTree
                            node={crit.condition_tree}
                            compositeStatus={matchingFinding?.status}
                            onInspectEvidence={openEvidenceDrawer}
                          />
                        </div>
                      );
                    })}
                  </div>
                </Card>
              )}

              <Card title="Financial & Experience Criteria Outcomes" bodyClassName="p-0">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Criterion</th>
                        <th className="px-4 py-2.5">Expected</th>
                        <th className="px-4 py-2.5">Observed</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5 text-right">Review</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {expFindings.map((f) => (
                        <tr key={f.finding_id}>
                          <td className="px-4 py-2.5 font-medium">{f.reason}</td>
                          <td className="px-4 py-2.5 font-mono">{f.expected_value || '—'}</td>
                          <td className="px-4 py-2.5 font-mono">{f.observed_value || 'Unavailable'}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={f.status} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                openEvidenceDrawer({
                                  title: `Eligibility Finding — ${f.criterion_id}`,
                                  requirement: f.expected_value,
                                  observedValue: f.observed_value,
                                  status: f.status,
                                  explanation: f.reason,
                                  flags: f.rule_flags || [],
                                  references: f.evidence || [],
                                  finding: f,
                                })
                              }
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                            >
                              Evidence & Override
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}

          {tab === 'formulas' && (
            <FormulaPanel
              formulas={analysisResult.tender_summary.formulas || []}
              formulaResults={selectedEval.formula_results || []}
              analysisId={analysisResult.analysis_id}
              contractorId={selectedEval.contractor_id}
              currency={currency}
              onEvaluated={() =>
                loadProjectBundle(projectId, { preferredAnalysisId: analysisResult.analysis_id })
              }
              onInspectEvidence={openEvidenceDrawer}
            />
          )}

          {tab === 'equipment' && (
            <Card title="Equipment Compliance Breakdown" bodyClassName="p-0">
              {!selectedEval.equipment_findings?.length ? (
                <p className="p-4 text-xs text-[#64748B]">No per-contractor equipment findings recorded.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Requirement</th>
                        <th className="px-4 py-2.5">Expected</th>
                        <th className="px-4 py-2.5">Submitted</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {selectedEval.equipment_findings.map((ef) => (
                        <tr key={ef.finding_id}>
                          <td className="px-4 py-2.5">{ef.reason}</td>
                          <td className="px-4 py-2.5">{ef.expected_value || '—'}</td>
                          <td className="px-4 py-2.5">{ef.observed_value || 'Missing'}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={ef.status} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                openEvidenceDrawer({
                                  title: `Equipment — ${ef.criterion_id}`,
                                  requirement: ef.expected_value,
                                  observedValue: ef.observed_value,
                                  status: ef.status,
                                  explanation: ef.reason,
                                  references: ef.evidence || [],
                                  finding: ef,
                                })
                              }
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          )}

          {tab === 'personnel' && (
            <Card title="Key Personnel Compliance Breakdown" bodyClassName="p-0">
              {!selectedEval.personnel_findings?.length ? (
                <p className="p-4 text-xs text-[#64748B]">No per-contractor personnel findings recorded.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Role & Evaluation</th>
                        <th className="px-4 py-2.5">Expected</th>
                        <th className="px-4 py-2.5">Submitted</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0] bg-white">
                      {selectedEval.personnel_findings.map((pf) => (
                        <tr key={pf.finding_id}>
                          <td className="px-4 py-2.5">{pf.reason}</td>
                          <td className="px-4 py-2.5">{pf.expected_value || '—'}</td>
                          <td className="px-4 py-2.5">{pf.observed_value || 'Missing'}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={pf.status} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                openEvidenceDrawer({
                                  title: `Personnel — ${pf.criterion_id}`,
                                  requirement: pf.expected_value,
                                  observedValue: pf.observed_value,
                                  status: pf.status,
                                  explanation: pf.reason,
                                  references: pf.evidence || [],
                                  finding: pf,
                                })
                              }
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
