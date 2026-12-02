import React, { useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useWorkspace } from '../../context/WorkspaceContext';
import { StackedStatusChart } from '../../components/charts/StackedStatusChart';
import {
  Card,
  EmptyState,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { FROZEN_SCOPE_PRECEDENCE } from '../../utils/formatters';

export function TechnicalCompliancePage() {
  const { projectId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { bundle, openEvidenceDrawer } = useWorkspace();
  const { analysisResult } = bundle;

  const contractorEvals = analysisResult?.contractor_evaluations || [];
  const selectedCid =
    searchParams.get('contractorId') || contractorEvals[0]?.contractor_id || '';
  const selectedEval =
    contractorEvals.find((ev) => ev.contractor_id === selectedCid) || null;

  const [categoryFilter, setCategoryFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');

  const findings = useMemo(() => {
    const all = selectedEval?.criterion_findings || [];
    return all.filter((f) => {
      if (categoryFilter !== 'all' && f.category !== categoryFilter) return false;
      if (statusFilter !== 'all' && f.status !== statusFilter) return false;
      return true;
    });
  }, [selectedEval, categoryFilter, statusFilter]);

  const scopeFindings = selectedEval?.scope_findings || [];
  const criteriaById = Object.fromEntries(
    (analysisResult?.tender_summary?.criteria || []).map((c) => [c.criterion_id, c])
  );

  // Explicit denominator excluding Unavailable items for transparent coverage reporting
  const scopeEvaluable = scopeFindings.filter((s) => s.status !== 'Not Found');
  const scopeIncluded = scopeFindings.filter((s) => s.status === 'Included');

  return (
    <div>
      <PageHeader
        title="Technical Compliance & Scope Coverage"
        subtitle="Preserves strict AGENTS.md scope precedence (Excluded > Partial > Unclear > Included) and uncalibrated confidence transparency."
        actions={
          contractorEvals.length > 0 && (
            <select
              aria-label="Select contractor evaluation"
              value={selectedCid}
              onChange={(e) => setSearchParams({ contractorId: e.target.value })}
              className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium"
            >
              {contractorEvals.map((ev) => (
                <option key={ev.contractor_id} value={ev.contractor_id}>
                  {ev.contractor_profile?.contractor_name || ev.contractor_id} ({ev.evaluation_status})
                </option>
              ))}
            </select>
          )
        }
      />

      {!selectedEval ? (
        <EmptyState
          title="No Contractor Evaluation Available"
          description="Run an evaluation in the Evaluation Hub to inspect technical criteria findings and scope coverage."
        />
      ) : (
        <div className="space-y-4">
          <NoticeBanner tone="info" title="Scope Precedence & Confidence Governance">
            Binding precedence order: <strong>{FROZEN_SCOPE_PRECEDENCE.join(' > ')}</strong>. Relevant text is never labeled <strong>Not Found</strong>. Uncalibrated V2 model confidence remains explicitly marked <strong>Uncalibrated</strong> rather than displaying a synthetic percentage.
          </NoticeBanner>

          <StackedStatusChart
            title="Contractor Compliance Outcomes Across All Evaluated Bidders"
            subtitle="Counts derived from backend criterion findings per contractor"
            data={contractorEvals.map((ev) => {
              const allF = ev.criterion_findings || [];
              return {
                name: ev.contractor_profile?.contractor_name || ev.contractor_id,
                meets: allF.filter((f) => f.status === 'Meets Requirement').length,
                deviation: allF.filter((f) => f.status === 'Deviation').length,
                insufficient: allF.filter((f) => f.status === 'Insufficient Evidence').length,
                review: allF.filter((f) => f.status === 'Requires Review').length,
              };
            })}
            series={[
              { key: 'meets', label: 'Meets Requirement', color: '#15803D' },
              { key: 'deviation', label: 'Deviation', color: '#B91C1C' },
              { key: 'insufficient', label: 'Insufficient Evidence', color: '#7C3AED' },
              { key: 'review', label: 'Requires Review', color: '#B45309' },
            ]}
          />

          <Card title="Technical & Criterion Compliance Findings" actions={
            <div className="flex flex-wrap gap-2 text-xs">
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter finding category"
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1"
              >
                <option value="all">All Categories</option>
                <option value="technical">Technical</option>
                <option value="financial">Financial</option>
                <option value="experience">Experience</option>
                <option value="documentation">Documentation</option>
                <option value="timeline">Timeline</option>
                <option value="scope">Scope</option>
                <option value="commercial">Commercial</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter finding status"
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1"
              >
                <option value="all">All Statuses</option>
                <option value="Meets Requirement">Meets Requirement</option>
                <option value="Deviation">Deviation</option>
                <option value="Insufficient Evidence">Insufficient Evidence</option>
                <option value="Requires Review">Requires Review</option>
                <option value="Unavailable">Unavailable</option>
              </select>
            </div>
          } bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">Criterion</th>
                    <th className="px-3 py-2.5">Expected</th>
                    <th className="px-3 py-2.5">Observed</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5">Rule & Evidence Flags</th>
                    <th className="px-3 py-2.5">Confidence</th>
                    <th className="px-3 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {findings.map((f) => {
                    const crit = criteriaById[f.criterion_id];
                    return (
                      <tr key={f.finding_id} className="align-top hover:bg-slate-50">
                        <td className="max-w-xs px-3 py-2.5">
                          <div className="font-semibold text-[#0F172A]">
                            {crit?.title || f.criterion_id}
                          </div>
                          <div className="mt-0.5 text-[11px] text-[#64748B] capitalize">
                            {f.category} {crit?.comparison_operator ? `· op: ${crit.comparison_operator}` : ''}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px]">{f.expected_value || '—'}</td>
                        <td className="px-3 py-2.5 font-mono text-[11px]">{f.observed_value || 'Unavailable'}</td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={f.status} />
                          {f.requires_human_review && (
                            <div className="mt-1 text-[10px] font-medium text-[#B45309]">Review Required</div>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap gap-1">
                            {(f.rule_flags || []).map((flg) => (
                              <span key={flg} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-[#475569]">
                                {flg}
                              </span>
                            ))}
                          </div>
                          <p className="mt-1 text-[11px] text-[#475569]">{f.reason}</p>
                        </td>
                        <td className="px-3 py-2.5 text-[11px] text-[#7C3AED]">
                          {f.confidence === null || f.confidence === undefined
                            ? 'Uncalibrated'
                            : `${(f.confidence * 100).toFixed(0)}%`}
                        </td>
                        <td className="px-3 py-2.5 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() =>
                              openEvidenceDrawer({
                                title: crit?.title || f.criterion_id,
                                requirement: f.expected_value,
                                observedValue: f.observed_value,
                                status: f.status,
                                explanation: f.reason,
                                flags: f.rule_flags || [],
                                references: f.evidence || [],
                                finding: f,
                              })
                            }
                            className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-[#2563EB] hover:bg-blue-50"
                          >
                            Evidence & Review
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title={`Frozen Scope Coverage Breakdown (${scopeFindings.length} items)`}
            subtitle={`Strictly Included: ${scopeIncluded.length} / ${scopeFindings.length} total (${scopeEvaluable.length} items with located evidence)`}
            bodyClassName="p-0"
          >
            {scopeFindings.length === 0 ? (
              <p className="p-4 text-xs text-[#64748B]">No scope-coverage items generated for this contractor.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                  <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                    <tr>
                      <th className="px-3 py-2.5">Criterion</th>
                      <th className="px-3 py-2.5">Scope Status</th>
                      <th className="px-3 py-2.5">Reasoning & Precedence Flags</th>
                      <th className="px-3 py-2.5 text-right">Evidence</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0] bg-white">
                    {scopeFindings.map((sf) => (
                      <tr key={sf.finding_id}>
                        <td className="px-3 py-2.5 font-medium">
                          {criteriaById[sf.criterion_id]?.title || sf.criterion_id}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={sf.status} />
                        </td>
                        <td className="px-3 py-2.5 text-[#475569]">
                          <div>{sf.reason}</div>
                          {sf.rule_flags?.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {sf.rule_flags.map((flg) => (
                                <span key={flg} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px]">
                                  {flg}
                                </span>
                              ))}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() =>
                              openEvidenceDrawer({
                                title: `Scope — ${criteriaById[sf.criterion_id]?.title || sf.criterion_id}`,
                                status: sf.status,
                                explanation: sf.reason,
                                flags: sf.rule_flags || [],
                                references: sf.evidence || [],
                              })
                            }
                            className="focus-ring rounded border border-[#E2E8F0] px-2 py-1 text-[11px] text-[#2563EB]"
                          >
                            Sources ({sf.evidence?.length || 0})
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
