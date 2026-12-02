import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { Lock } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useWorkspace } from '../../context/WorkspaceContext';
import { FinancialLockBanner } from '../../components/layout/FinancialLockBanner';
import {
  Card,
  EmptyState,
  MetricCard,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatCompactCrore, formatMoney, formatPercent } from '../../utils/formatters';

export function FinancialAnalysisPage() {
  const { projectId } = useParams();
  const { bundle } = useWorkspace();
  const { project, stages, analysisResult } = bundle;

  const hasRestricted = (stages?.restricted_document_ids?.length || 0) > 0;
  const finUnlocked = Boolean(stages?.financial_stage_unlocked);
  const locked = hasRestricted && !finUnlocked;

  const currency = analysisResult?.tender_summary?.currency || project?.currency || 'INR';
  const estBudgetRaw = analysisResult?.tender_summary?.estimated_budget ?? null;
  const openBudgetConflict = (analysisResult?.tender_summary?.tender_conflicts || []).some(
    (c) => c.resolution_status !== 'resolved' && String(c.topic).includes('budget')
  );

  const contractorEvals = analysisResult?.contractor_evaluations || [];
  const nameByCid = Object.fromEntries(
    contractorEvals.map((ev) => [ev.contractor_id, ev.contractor_profile?.contractor_name || ev.contractor_id])
  );

  const finRows = analysisResult?.financial_comparison?.length
    ? analysisResult.financial_comparison
    : contractorEvals.map((ev) => ev.financial_summary);

  const chartData = finRows
    .filter((f) => f.quoted_amount !== null || f.leveled_cost !== null)
    .map((f) => ({
      name: nameByCid[f.contractor_id] || f.contractor_id,
      quotedNum: f.quoted_amount !== null && f.quoted_amount !== undefined ? Number(f.quoted_amount) : null,
      leveledNum: f.leveled_cost !== null && f.leveled_cost !== undefined ? Number(f.leveled_cost) : null,
      deviationPct:
        f.budget_deviation_percent !== null && f.budget_deviation_percent !== undefined
          ? Number(f.budget_deviation_percent)
          : null,
      quotedExact: formatMoney(f.quoted_amount, currency),
      leveledExact: formatMoney(f.leveled_cost, currency),
      taxInclusion: f.tax_inclusion,
    }));

  const deviationChartData = chartData.filter((d) => d.deviationPct !== null && !openBudgetConflict);

  return (
    <div>
      <PageHeader
        title="Financial Analysis Dashboard"
        subtitle="Decimal-exact tender financial comparison with tax-basis awareness and arithmetic audit checks."
      />

      <FinancialLockBanner projectId={projectId} stages={stages} />

      {locked ? (
        <Card>
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <Lock className="h-8 w-8 text-[#B45309]" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold text-[#0F172A]">
              Financial Analysis Locked Until Authorized Stage Transition
            </h2>
            <p className="mt-1 max-w-md text-xs text-[#64748B]">
              Financial totals, unit rates, and comparison charts are withheld while stage-restricted financial submissions remain locked (`403 FINANCIAL_STAGE_LOCKED`).
            </p>
            <Link
              to={`/projects/${projectId}/stages`}
              className="focus-ring mt-4 rounded bg-[#172554] px-4 py-2 text-xs font-medium text-white"
            >
              Open Stage Authorization
            </Link>
          </div>
        </Card>
      ) : !analysisResult ? (
        <EmptyState
          title="No Financial Evaluation Available"
          description="Complete an evaluation run in the Evaluation Hub to inspect financial comparisons."
        />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <MetricCard
              title="Estimated Project Budget"
              value={openBudgetConflict ? 'Requires Review' : formatMoney(estBudgetRaw, currency)}
              subtitle={openBudgetConflict ? 'Conflicting tender budget clauses open' : 'Authoritative tender baseline'}
              tone={openBudgetConflict ? 'warning' : 'default'}
            />
            <MetricCard
              title="Contractors Compared"
              value={finRows.length}
              subtitle="Backend Decimal summaries"
            />
            <MetricCard
              title="Total Arithmetic Discrepancies"
              value={finRows.reduce((s, r) => s + (r.arithmetic_discrepancy_count || 0), 0)}
              tone={
                finRows.some((r) => (r.arithmetic_discrepancy_count || 0) > 0)
                  ? 'warning'
                  : 'success'
              }
            />
          </div>

          {finRows.some((r) => r.has_unresolved_adjustments) && (
            <NoticeBanner tone="warning" title="Tax / Adjustment Basis Notice">
              One or more contractors have unresolved tax or adjustment differences; review tax inclusion status before comparing leveled totals directly.
            </NoticeBanner>
          )}

          {chartData.length > 0 && (
            <Card
              title="Quoted vs. Comparable Adjusted Totals"
              subtitle={`Compact axis in ${currency} (${currency === 'INR' ? 'Crores/Lakhs' : currency}); hover bars for exact backend Decimal figures`}
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 20, left: 20, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis
                      domain={[0, 'auto']}
                      tickFormatter={(v) => (currency === 'INR' ? formatCompactCrore(v) : String(v))}
                      tick={{ fontSize: 11, fill: '#475569' }}
                    />
                    <Tooltip
                      formatter={(val, name, props) => {
                        const exact =
                          name === 'Quoted Total'
                            ? props?.payload?.quotedExact
                            : props?.payload?.leveledExact;
                        return [exact || formatMoney(val, currency), name];
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    {!openBudgetConflict && estBudgetRaw !== null && Number.isFinite(Number(estBudgetRaw)) && (
                      <ReferenceLine
                        y={Number(estBudgetRaw)}
                        stroke="#B45309"
                        strokeDasharray="4 4"
                        label={{ value: 'Est. Budget', fill: '#B45309', fontSize: 11 }}
                      />
                    )}
                    <Bar dataKey="quotedNum" name="Quoted Total" fill="#2563EB" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="leveledNum" name="Leveled / Comparable" fill="#14233D" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {deviationChartData.length > 0 && (
            <Card
              title="Budget Variance Percentage vs. Authoritative Estimate"
              subtitle="Positive values indicate above-budget quotes; negative values indicate below-estimate quotes (%)"
            >
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={deviationChartData} margin={{ top: 10, right: 20, left: 20, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: '#475569' }} />
                    <Tooltip formatter={(val) => [`${val}%`, 'Budget Variance']} />
                    <ReferenceLine y={0} stroke="#0F172A" />
                    <Bar dataKey="deviationPct" name="Budget Deviation (%)" fill="#B45309" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          <Card title="Authoritative Decimal Financial Breakdown" bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">Contractor</th>
                    <th className="px-3 py-2.5 text-right">Quoted Total</th>
                    <th className="px-3 py-2.5 text-right">Base Amount</th>
                    <th className="px-3 py-2.5 text-right">Tax Amount</th>
                    <th className="px-3 py-2.5">Tax Treatment</th>
                    <th className="px-3 py-2.5 text-right">Discounts / Add.</th>
                    <th className="px-3 py-2.5 text-right">Computed BOQ</th>
                    <th className="px-3 py-2.5 text-right">Budget Deviation</th>
                    <th className="px-3 py-2.5 text-right">Leveled Cost</th>
                    <th className="px-3 py-2.5">Arith. Flags</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {finRows.map((row) => (
                    <tr key={row.contractor_id} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-medium text-[#0F172A]">
                        {nameByCid[row.contractor_id] || row.contractor_id}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.quoted_amount, row.currency || currency)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.base_amount, row.currency || currency)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.tax_amount, row.currency || currency)}
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={row.tax_inclusion} />
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {row.discount_amount !== null || row.additional_charges !== null
                          ? `${formatMoney(row.discount_amount, row.currency || currency, { emptyLabel: '0' })} / ${formatMoney(row.additional_charges, row.currency || currency, { emptyLabel: '0' })}`
                          : 'Unavailable'}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.computed_boq_total, row.currency || currency)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.budget_deviation, row.currency || currency)}{' '}
                        {row.budget_deviation_percent !== null && row.budget_deviation_percent !== undefined
                          ? `(${formatPercent(row.budget_deviation_percent)})`
                          : ''}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono font-semibold tabular-nums">
                        {formatMoney(row.leveled_cost, row.currency || currency)}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums">
                        {row.arithmetic_discrepancy_count > 0 ? (
                          <StatusBadge
                            status="Deviation"
                            label={`${row.arithmetic_discrepancy_count} Discrepancies`}
                          />
                        ) : (
                          <StatusBadge status="Included" label="Consistent" />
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
