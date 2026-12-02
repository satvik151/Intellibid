import React, { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Check, Copy, Printer } from 'lucide-react';
import { useWorkspace } from '../../context/WorkspaceContext';
import { StackedStatusChart } from '../../components/charts/StackedStatusChart';
import {
  Card,
  EmptyState,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

export function RiskRegisterPage() {
  const { projectId } = useParams();
  const { bundle, openEvidenceDrawer } = useWorkspace();
  const { analysisResult, tenderAnalysis } = bundle;

  const [severityFilter, setSeverityFilter] = useState('all');
  const [contractorFilter, setContractorFilter] = useState('all');
  const [copiedId, setCopiedId] = useState(null);

  const evals = analysisResult?.contractor_evaluations || [];
  const nameByCid = Object.fromEntries(
    evals.map((e) => [e.contractor_id, e.contractor_profile?.contractor_name || e.contractor_id])
  );

  const allRisks = useMemo(
    () =>
      evals.flatMap((ev) =>
        (ev.risks || []).map((r) => ({
          ...r,
          contractor_name: nameByCid[r.contractor_id] || r.contractor_id,
        }))
      ),
    [evals, nameByCid]
  );

  const filteredRisks = allRisks.filter((r) => {
    if (severityFilter !== 'all' && r.severity !== severityFilter) return false;
    if (contractorFilter !== 'all' && r.contractor_id !== contractorFilter) return false;
    return true;
  });

  const tenderConflicts =
    (analysisResult?.tender_summary || tenderAnalysis?.tender_summary)?.tender_conflicts || [];

  const clarifications = evals.flatMap((ev) => {
    const fromStrings = (ev.clarification_questions || []).map((q, idx) => ({
      id: `${ev.contractor_id}-q-${idx}`,
      contractorName: ev.contractor_profile?.contractor_name || ev.contractor_id,
      question: q,
      finding: null,
    }));
    const fromFindings = (ev.criterion_findings || [])
      .filter((f) => f.clarification_question)
      .map((f) => ({
        id: f.finding_id,
        contractorName: ev.contractor_profile?.contractor_name || ev.contractor_id,
        question: f.clarification_question,
        finding: f,
      }));
    return [...fromFindings, ...fromStrings];
  });

  const handleCopy = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Clipboard blocked in restricted context
    }
  };

  return (
    <div>
      <PageHeader
        title="Risk Register & Clarifications Workspace"
        subtitle="Audit compliance risks, tender conflicts, and contractor clarification queries requiring committee attention."
        actions={
          <button
            type="button"
            onClick={() => window.print()}
            className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#172554] hover:bg-slate-50"
          >
            <Printer className="h-3.5 w-3.5" aria-hidden="true" />
            Print Risks & Clarifications
          </button>
        }
      />

      <NoticeBanner tone="info" title="Severity Definition">
        Severity levels (`high`, `medium`, `low`, `informational`) indicate procurement review priority—not a statistical prediction or validated probability of future project failure.
      </NoticeBanner>

      {tenderConflicts.length > 0 && (
        <Card
          title={`Tender-Level Inconsistencies (${tenderConflicts.length})`}
          actions={
            <Link to={`/projects/${projectId}/tender`} className="text-xs font-medium text-[#2563EB] hover:underline">
              Resolve in Tender Intelligence
            </Link>
          }
          className="mb-4"
        >
          <ul className="divide-y divide-[#E2E8F0] text-xs">
            {tenderConflicts.map((c) => (
              <li key={c.conflict_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div>
                  <span className="font-semibold text-[#0F172A]">{c.topic}: </span>
                  <span className="text-[#475569]">{c.description}</span>
                </div>
                <StatusBadge status={c.resolution_status} />
              </li>
            ))}
          </ul>
        </Card>
      )}

      {!analysisResult ? (
        <EmptyState
          title="No Contractor Risks Generated"
          description="Run an evaluation in Evaluation Hub to surface compliance deviations, missing evidence, and clarification items."
        />
      ) : (
        <div className="space-y-4">
          <StackedStatusChart
            title="Contractor Risk Priority Distribution"
            subtitle="Severity reflects procurement review priority, not failure probability"
            data={evals.map((ev) => {
              const cr = ev.risks || [];
              return {
                name: ev.contractor_profile?.contractor_name || ev.contractor_id,
                high: cr.filter((r) => r.severity === 'high').length,
                medium: cr.filter((r) => r.severity === 'medium').length,
                low: cr.filter((r) => r.severity === 'low').length,
                informational: cr.filter((r) => r.severity === 'informational').length,
              };
            })}
            series={[
              { key: 'high', label: 'High Priority', color: '#B91C1C' },
              { key: 'medium', label: 'Medium', color: '#B45309' },
              { key: 'low', label: 'Low', color: '#2563EB' },
              { key: 'informational', label: 'Informational', color: '#64748B' },
            ]}
          />

          <Card
            title={`Contractor Risk Register (${filteredRisks.length})`}
            actions={
              <div className="flex flex-wrap gap-2 text-xs no-print">
                <select
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  aria-label="Filter severity"
                  className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1"
                >
                  <option value="all">All Severities</option>
                  <option value="high">High Priority</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                  <option value="informational">Informational</option>
                </select>
                <select
                  value={contractorFilter}
                  onChange={(e) => setContractorFilter(e.target.value)}
                  aria-label="Filter contractor"
                  className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1"
                >
                  <option value="all">All Contractors</option>
                  {evals.map((ev) => (
                    <option key={ev.contractor_id} value={ev.contractor_id}>
                      {ev.contractor_profile?.contractor_name || ev.contractor_id}
                    </option>
                  ))}
                </select>
              </div>
            }
            bodyClassName="p-0"
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">Severity</th>
                    <th className="px-3 py-2.5">Category</th>
                    <th className="px-3 py-2.5">Contractor</th>
                    <th className="px-3 py-2.5">Risk & Explanation</th>
                    <th className="px-3 py-2.5">Suggested Action</th>
                    <th className="px-3 py-2.5">State</th>
                    <th className="px-3 py-2.5 text-right no-print">Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {filteredRisks.map((r) => (
                    <tr key={r.risk_id} className="align-top">
                      <td className="px-3 py-2.5"><StatusBadge status={r.severity} /></td>
                      <td className="px-3 py-2.5 capitalize">{r.category}</td>
                      <td className="px-3 py-2.5 font-medium">{r.contractor_name}</td>
                      <td className="max-w-md px-3 py-2.5">
                        <div className="font-semibold text-[#0F172A]">{r.title}</div>
                        <p className="mt-0.5 text-[#475569]">{r.explanation}</p>
                      </td>
                      <td className="max-w-xs px-3 py-2.5 text-[#475569]">{r.suggested_action}</td>
                      <td className="px-3 py-2.5"><StatusBadge status={r.resolution_status} /></td>
                      <td className="px-3 py-2.5 text-right no-print">
                        <button
                          type="button"
                          onClick={() =>
                            openEvidenceDrawer({
                              title: `Risk — ${r.title}`,
                              status: r.severity,
                              explanation: r.explanation,
                              references: r.evidence || [],
                            })
                          }
                          className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                        >
                          Sources ({r.evidence?.length || 0})
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title={`Draft Contractor Clarifications (${clarifications.length})`}>
            {clarifications.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No clarification queries generated for this run.
              </p>
            ) : (
              <ul className="divide-y divide-[#E2E8F0] text-xs">
                {clarifications.map((item) => (
                  <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0 flex-1">
                      <div className="font-semibold text-[#0F172A]">{item.contractorName}</div>
                      <p className="mt-0.5 text-[#334155]">{item.question}</p>
                    </div>
                    <div className="flex items-center gap-1.5 no-print">
                      <button
                        type="button"
                        onClick={() => handleCopy(item.id, item.question)}
                        className="focus-ring inline-flex items-center gap-1 rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px]"
                      >
                        {copiedId === item.id ? (
                          <>
                            <Check className="h-3 w-3 text-[#15803D]" aria-hidden="true" />
                            Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" aria-hidden="true" />
                            Copy
                          </>
                        )}
                      </button>
                      {item.finding && (
                        <button
                          type="button"
                          onClick={() =>
                            openEvidenceDrawer({
                              title: `Clarification Finding — ${item.finding.criterion_id}`,
                              requirement: item.finding.expected_value,
                              observedValue: item.finding.observed_value,
                              status: item.finding.status,
                              explanation: item.finding.reason,
                              references: item.finding.evidence || [],
                              finding: item.finding,
                            })
                          }
                          className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                        >
                          Inspect & Review
                        </button>
                      )}
                    </div>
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
