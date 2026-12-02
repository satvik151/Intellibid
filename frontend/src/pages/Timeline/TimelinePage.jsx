import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  MetricCard,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

export function TimelinePage() {
  const { bundle, openEvidenceDrawer } = useWorkspace();
  const { analysisResult, tenderAnalysis } = bundle;

  const ts = analysisResult?.tender_summary || tenderAnalysis?.tender_summary;
  const evals = analysisResult?.contractor_evaluations || [];

  const tenderDur = ts?.completion_duration ?? null;
  const tenderUnit = ts?.completion_duration_unit || null;

  const normalizeUnit = (u) => String(u || '').trim().toLowerCase().replace(/s$/, '');
  const tUnitNorm = normalizeUnit(tenderUnit);

  const rows = evals.map((ev) => {
    const p = ev.contractor_profile;
    const pDur = p?.proposed_duration ?? null;
    const pUnit = p?.proposed_duration_unit || null;
    const compatible =
      tenderDur !== null &&
      pDur !== null &&
      tUnitNorm &&
      normalizeUnit(pUnit) === tUnitNorm;
    const diff = compatible ? pDur - tenderDur : null;
    const timelineFindings = (ev.criterion_findings || []).filter(
      (f) => f.category === 'timeline'
    );
    return {
      contractorId: ev.contractor_id,
      name: p?.contractor_name || ev.contractor_id,
      proposedDuration: pDur,
      proposedUnit: pUnit,
      compatible,
      diff,
      timelineFinding: timelineFindings[0] || null,
    };
  });

  const compatibleChartRows = rows
    .filter((r) => r.compatible)
    .map((r) => ({
      name: r.name,
      duration: r.proposedDuration,
    }));

  return (
    <div>
      <PageHeader
        title="Completion Timeline Comparison"
        subtitle="Compares contractor proposed completion commitments against tender duration without silent unit conversions."
      />

      {!ts ? (
        <EmptyState
          title="No Timeline Data Extracted"
          description="Run Tender Intelligence and Evaluation to inspect completion schedules."
        />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricCard
              title="Tender Completion Limit"
              value={tenderDur !== null ? `${tenderDur} ${tenderUnit || ''}` : 'Unavailable'}
              subtitle="Declared tender duration"
            />
            <MetricCard
              title="Compatible Unit Proposals"
              value={compatibleChartRows.length}
              subtitle={`Matching unit: ${tenderUnit || 'Unspecified'}`}
            />
            <MetricCard
              title="Ambiguous / Incompatible Units"
              value={rows.filter((r) => r.proposedDuration !== null && !r.compatible).length}
              tone={
                rows.some((r) => r.proposedDuration !== null && !r.compatible)
                  ? 'warning'
                  : 'default'
              }
            />
          </div>

          <NoticeBanner tone="info" title="Schedule Interpretation Boundary">
            Values reflect contractor-proposed contract durations from submitted bids—not predictive construction delay forecasts. Incompatible units (e.g., months vs. days) are flagged explicitly rather than silently converted.
          </NoticeBanner>

          {compatibleChartRows.length > 0 && (
            <Card title={`Proposed Duration (${tenderUnit})`}>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={compatibleChartRows}
                    layout="vertical"
                    margin={{ top: 10, right: 24, left: 40, bottom: 10 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis type="number" domain={[0, 'auto']} tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={140} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val) => [`${val} ${tenderUnit}`, 'Proposed']} />
                    {tenderDur !== null && (
                      <ReferenceLine
                        x={tenderDur}
                        stroke="#B91C1C"
                        strokeDasharray="4 4"
                        label={{ value: 'Max Limit', fill: '#B91C1C', fontSize: 11 }}
                      />
                    )}
                    <Bar dataKey="duration" fill="#2563EB" barSize={22} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          <Card title="Contractor Duration Matrix" bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-4 py-2.5">Contractor</th>
                    <th className="px-4 py-2.5">Proposed Duration</th>
                    <th className="px-4 py-2.5">Variance vs Tender</th>
                    <th className="px-4 py-2.5">Backend Finding Status</th>
                    <th className="px-4 py-2.5 text-right">Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {rows.map((r) => (
                    <tr key={r.contractorId}>
                      <td className="px-4 py-2.5 font-medium">{r.name}</td>
                      <td className="px-4 py-2.5 font-mono">
                        {r.proposedDuration !== null
                          ? `${r.proposedDuration} ${r.proposedUnit || ''}`
                          : 'Unavailable'}
                      </td>
                      <td className="px-4 py-2.5 font-mono">
                        {r.compatible
                          ? `${r.diff > 0 ? `+${r.diff}` : r.diff} ${tenderUnit}`
                          : r.proposedDuration !== null
                            ? 'Incompatible / Ambiguous Units'
                            : 'Unavailable'}
                      </td>
                      <td className="px-4 py-2.5">
                        {r.timelineFinding ? (
                          <StatusBadge status={r.timelineFinding.status} />
                        ) : (
                          'No specific finding'
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {r.timelineFinding && (
                          <button
                            type="button"
                            onClick={() =>
                              openEvidenceDrawer({
                                title: `Timeline — ${r.name}`,
                                requirement:
                                  tenderDur !== null ? `${tenderDur} ${tenderUnit || ''}` : null,
                                observedValue:
                                  r.proposedDuration !== null
                                    ? `${r.proposedDuration} ${r.proposedUnit || ''}`
                                    : null,
                                status: r.timelineFinding.status,
                                explanation: r.timelineFinding.reason,
                                references: r.timelineFinding.evidence || [],
                                finding: r.timelineFinding,
                              })
                            }
                            className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                          >
                            Evidence
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
