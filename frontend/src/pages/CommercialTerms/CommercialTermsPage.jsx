import React from 'react';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

export function CommercialTermsPage() {
  const { bundle, openEvidenceDrawer } = useWorkspace();
  const { analysisResult, tenderAnalysis } = bundle;

  const ts = analysisResult?.tender_summary || tenderAnalysis?.tender_summary;
  const evals = analysisResult?.contractor_evaluations || [];

  return (
    <div>
      <PageHeader
        title="Commercial & Contractual Terms Comparison"
        subtitle="Side-by-side payment, tax, warranty, exclusions, qualifications, and tender pricing rules."
      />

      {!analysisResult ? (
        <EmptyState
          title="No Commercial Evaluation Yet"
          description="Complete contractor evaluation to inspect declared commercial terms, qualifications, and explicit exclusions."
        />
      ) : (
        <div className="space-y-4">
          <NoticeBanner tone="info" title="Advisory Comparison Only">
            Commercial clauses and qualifications are surfaced directly from extracted contractor text and approved criteria. IntelliBid does not render legal validity judgments.
          </NoticeBanner>

          {ts?.pricing_rules?.length > 0 && (
            <Card title="Governing Tender BOQ Pricing Provisions">
              <ul className="grid grid-cols-1 gap-2 text-xs md:grid-cols-2">
                {ts.pricing_rules.map((pr) => (
                  <li key={pr.rule_id} className="rounded border border-[#E2E8F0] bg-slate-50 p-2.5">
                    <div className="font-mono font-semibold text-[#172554]">{pr.rule_type}</div>
                    <p className="mt-1 text-[#475569]">{pr.description}</p>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <Card title="Side-by-Side Contractor Commercial Profile" bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">Contractor</th>
                    <th className="px-3 py-2.5">Tax Basis</th>
                    <th className="px-3 py-2.5">Payment Terms</th>
                    <th className="px-3 py-2.5">Warranty / Defect Liability</th>
                    <th className="px-3 py-2.5">Explicit Exclusions</th>
                    <th className="px-3 py-2.5">Qualifications & Clauses</th>
                    <th className="px-3 py-2.5 text-right">Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {evals.map((ev) => {
                    const p = ev.contractor_profile;
                    const commFinding = (ev.criterion_findings || []).find(
                      (f) => f.category === 'commercial' || f.category === 'contractual'
                    );
                    return (
                      <tr key={ev.contractor_id} className="align-top">
                        <td className="px-3 py-2.5 font-medium text-[#0F172A]">
                          {p?.contractor_name || ev.contractor_id}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={p?.tax_inclusion || 'unavailable'} />
                        </td>
                        <td className="px-3 py-2.5">{p?.payment_terms || 'Unavailable'}</td>
                        <td className="px-3 py-2.5">{p?.warranty || 'Unavailable'}</td>
                        <td className="max-w-xs px-3 py-2.5">
                          {p?.exclusions?.length ? (
                            <ul className="list-disc pl-4 text-[#B91C1C] space-y-0.5">
                              {p.exclusions.map((ex, i) => (
                                <li key={i}>{ex}</li>
                              ))}
                            </ul>
                          ) : (
                            <span className="text-[#64748B]">None stated</span>
                          )}
                        </td>
                        <td className="max-w-xs px-3 py-2.5">
                          {[...(p?.qualifications || []), ...(p?.commercial_terms || [])].length > 0 ? (
                            <ul className="list-disc pl-4 text-[#475569] space-y-0.5">
                              {[...(p?.qualifications || []), ...(p?.commercial_terms || [])].map(
                                (item, i) => (
                                  <li key={i}>{item}</li>
                                )
                              )}
                            </ul>
                          ) : (
                            <span className="text-[#64748B]">None extracted</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() =>
                              openEvidenceDrawer({
                                title: `Commercial Terms — ${p?.contractor_name || ev.contractor_id}`,
                                status: commFinding?.status || p?.tax_inclusion,
                                explanation:
                                  commFinding?.reason ||
                                  'Extracted commercial and contractual clauses.',
                                references: p?.source_references || [],
                                finding: commFinding || null,
                              })
                            }
                            className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-[11px] text-[#2563EB]"
                          >
                            Sources
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
