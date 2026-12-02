import React, { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Lock, Search } from 'lucide-react';
import { useWorkspace } from '../../context/WorkspaceContext';
import { FinancialLockBanner } from '../../components/layout/FinancialLockBanner';
import {
  Card,
  EmptyState,
  ModalDialog,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { BOQ_FLAG_DESCRIPTIONS, formatMoney } from '../../utils/formatters';

export function BOQComparisonPage() {
  const { projectId } = useParams();
  const { bundle, openEvidenceDrawer } = useWorkspace();
  const { project, stages, analysisResult } = bundle;

  const hasRestricted = (stages?.restricted_document_ids?.length || 0) > 0;
  const finUnlocked = Boolean(stages?.financial_stage_unlocked);
  const locked = hasRestricted && !finUnlocked;

  const contractorEvals = analysisResult?.contractor_evaluations || [];
  const [selectedCids, setSelectedCids] = useState(null);
  const [search, setSearch] = useState('');
  const [flagFilter, setFlagFilter] = useState('all');
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [detailRow, setDetailRow] = useState(null);

  const visibleCids = useMemo(() => {
    if (selectedCids !== null) return selectedCids;
    return contractorEvals.slice(0, 6).map((e) => e.contractor_id);
  }, [selectedCids, contractorEvals]);

  const activeEvals = contractorEvals.filter((e) => visibleCids.includes(e.contractor_id));
  const currency = analysisResult?.tender_summary?.currency || project?.currency || 'INR';

  // Index tender BOQ rows across contractor comparison payloads cleanly without recomputing math
  const matrixRows = useMemo(() => {
    const byKey = new Map();
    contractorEvals.forEach((ev) => {
      (ev.boq_comparison || []).forEach((row) => {
        const key = row.tender_boq_item_id;
        if (!byKey.has(key)) {
          byKey.set(key, {
            tender_boq_item_id: key,
            item_number: row.item_number,
            description: row.description,
            tender_quantity: row.tender_quantity,
            tender_unit: row.tender_unit,
            estimated_rate: row.estimated_rate,
            byContractor: {},
            allFlags: new Set(),
          });
        }
        const entry = byKey.get(key);
        entry.byContractor[ev.contractor_id] = row;
        (row.flags || []).forEach((f) => entry.allFlags.add(f));
        if (row.matching_method === 'unmatched') entry.allFlags.add('UNMATCHED');
      });
    });
    return Array.from(byKey.values());
  }, [contractorEvals]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return matrixRows.filter((r) => {
      if (q && !r.description.toLowerCase().includes(q) && !(r.item_number || '').toLowerCase().includes(q)) {
        return false;
      }
      if (flagFilter !== 'all' && !r.allFlags.has(flagFilter)) {
        return false;
      }
      return true;
    });
  }, [matrixRows, search, flagFilter]);

  const pagedRows = filteredRows.slice(page * pageSize, page * pageSize + pageSize);

  const toggleCid = (cid) => {
    setSelectedCids((prev) => {
      const current = prev === null ? visibleCids : prev;
      return current.includes(cid) ? current.filter((x) => x !== cid) : [...current, cid];
    });
  };

  return (
    <div>
      <PageHeader
        title="Multi-Contractor BOQ Comparison Matrix"
        subtitle="Line-by-line deterministic comparison preserving specification, quantity, unit, arithmetic, and deemed-included flags."
      />

      <FinancialLockBanner projectId={projectId} stages={stages} />

      {locked ? (
        <Card>
          <div className="flex items-center gap-3 text-xs text-[#B45309]">
            <Lock className="h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <div className="font-semibold">BOQ Rate Comparison Locked</div>
              <p>
                Authorize financial access in{' '}
                <Link to={`/projects/${projectId}/stages`} className="underline font-medium">
                  Stage Authorization
                </Link>{' '}
                to inspect contractor quoted BOQ rates.
              </p>
            </div>
          </div>
        </Card>
      ) : !analysisResult || matrixRows.length === 0 ? (
        <EmptyState
          title="No BOQ Comparison Rows Available"
          description="Run an evaluation with tender BOQ items and contractor submissions to compare rates, quantities, and technical specification alignment."
        />
      ) : (
        <div className="space-y-4">
          <Card title="Filter & Contractor Subset Controls">
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                <div className="relative md:col-span-2">
                  <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
                  <input
                    type="search"
                    value={search}
                    onChange={(e) => {
                      setPage(0);
                      setSearch(e.target.value);
                    }}
                    placeholder="Search tender BOQ item number or work description..."
                    aria-label="Search BOQ comparison"
                    className="focus-ring w-full rounded border border-[#E2E8F0] py-1.5 pr-3 pl-8"
                  />
                </div>
                <select
                  value={flagFilter}
                  onChange={(e) => {
                    setPage(0);
                    setFlagFilter(e.target.value);
                  }}
                  aria-label="Filter by discrepancy flag"
                  className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
                >
                  <option value="all">All Comparison Items ({matrixRows.length})</option>
                  <option value="SPECIFICATION_MISMATCH">Specification Mismatch Only</option>
                  <option value="QUANTITY_MISMATCH">Quantity Deviation Only</option>
                  <option value="UNIT_MISMATCH">Unit Mismatch Only</option>
                  <option value="ARITHMETIC_DISCREPANCY">Arithmetic Discrepancy Only</option>
                  <option value="DEEMED_INCLUDED">Deemed Included Only</option>
                  <option value="MODIFIED_DESCRIPTION">Modified Description Only</option>
                  <option value="UNMATCHED">Unmatched Items Only</option>
                </select>
              </div>

              {contractorEvals.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 border-t border-[#E2E8F0] pt-2">
                  <span className="font-medium text-[#64748B]">
                    Visible Contractors ({activeEvals.length} of {contractorEvals.length}):
                  </span>
                  {contractorEvals.map((ev) => (
                    <label
                      key={ev.contractor_id}
                      className="inline-flex items-center gap-1 rounded border border-[#E2E8F0] bg-slate-50 px-2 py-0.5 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={visibleCids.includes(ev.contractor_id)}
                        onChange={() => toggleCid(ev.contractor_id)}
                      />
                      <span>{ev.contractor_profile?.contractor_name || ev.contractor_id}</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
          </Card>

          <Card
            title={`Showing ${filteredRows.length === 0 ? 0 : page * pageSize + 1}–${Math.min((page + 1) * pageSize, filteredRows.length)} of ${filteredRows.length} BOQ Items`}
            actions={
              <div className="flex items-center gap-2 text-xs">
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPage(0);
                    setPageSize(Number(e.target.value));
                  }}
                  aria-label="Matrix page size"
                  className="focus-ring rounded border border-[#E2E8F0] bg-white px-2 py-1"
                >
                  {[25, 50, 100].map((n) => (
                    <option key={n} value={n}>
                      {n}/page
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 disabled:opacity-40"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={(page + 1) * pageSize >= filteredRows.length}
                  onClick={() => setPage((p) => p + 1)}
                  className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            }
            bodyClassName="p-0"
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="sticky left-0 z-10 bg-slate-50 px-3 py-2.5 border-r border-[#E2E8F0]">
                      Item
                    </th>
                    <th className="min-w-[260px] px-3 py-2.5">Tender Description & Qty</th>
                    <th className="px-3 py-2.5 text-right">Est. Rate</th>
                    {activeEvals.map((ev) => (
                      <th key={ev.contractor_id} className="min-w-[190px] border-l border-[#E2E8F0] px-3 py-2.5">
                        {ev.contractor_profile?.contractor_name || ev.contractor_id}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {pagedRows.map((row) => (
                    <tr
                      key={row.tender_boq_item_id}
                      onClick={() => setDetailRow(row)}
                      className="cursor-pointer align-top hover:bg-blue-50/40"
                    >
                      <td className="sticky left-0 z-10 border-r border-[#E2E8F0] bg-white px-3 py-2.5 font-mono font-medium">
                        {row.item_number || row.tender_boq_item_id}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="line-clamp-2 text-[#0F172A]">{row.description}</div>
                        <div className="mt-1 text-[11px] text-[#64748B]">
                          Qty: {row.tender_quantity ?? '—'} {row.tender_unit || ''}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        {formatMoney(row.estimated_rate, currency, { emptyLabel: '—' })}
                      </td>
                      {activeEvals.map((ev) => {
                        const cell = row.byContractor[ev.contractor_id];
                        if (!cell) {
                          return (
                            <td key={ev.contractor_id} className="border-l border-[#E2E8F0] px-3 py-2.5 text-[#64748B]">
                              Not evaluated
                            </td>
                          );
                        }
                        return (
                          <td key={ev.contractor_id} className="border-l border-[#E2E8F0] px-3 py-2.5">
                            <div className="font-mono font-medium tabular-nums">
                              {cell.flags?.includes('DEEMED_INCLUDED')
                                ? 'Blank (Deemed Incl.)'
                                : formatMoney(cell.contractor_rate, currency, { emptyLabel: 'Missing Rate' })}
                            </div>
                            <div className="mt-0.5 text-[11px] text-[#64748B] tabular-nums">
                              Amt: {formatMoney(cell.computed_amount ?? cell.submitted_amount, currency, { emptyLabel: '—' })}
                            </div>
                            <div className="mt-1 flex flex-wrap gap-1">
                              <StatusBadge status={cell.matching_method === 'unmatched' ? 'Not Found' : 'Included'} label={cell.matching_method} />
                              {(cell.flags || []).map((flag) => (
                                <StatusBadge key={flag} status="Deviation" label={flag} />
                              ))}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      <ModalDialog
        open={Boolean(detailRow)}
        title={detailRow ? `BOQ Item Detail — ${detailRow.item_number || detailRow.tender_boq_item_id}` : 'Item Detail'}
        onClose={() => setDetailRow(null)}
        maxWidth="max-w-3xl"
      >
        {detailRow && (
          <div className="space-y-4 text-xs">
            <div className="rounded border border-[#E2E8F0] bg-slate-50 p-3">
              <div className="font-semibold text-[#0F172A]">Original Tender Description</div>
              <p className="mt-1 whitespace-pre-wrap text-[#334155]">{detailRow.description}</p>
              <div className="mt-2 flex gap-4 text-[#64748B]">
                <span>Qty: <strong>{detailRow.tender_quantity ?? 'Unavailable'}</strong></span>
                <span>Unit: <strong>{detailRow.tender_unit || 'Unavailable'}</strong></span>
                <span>Est. Rate: <strong>{formatMoney(detailRow.estimated_rate, currency)}</strong></span>
              </div>
            </div>

            <div className="space-y-3">
              {activeEvals.map((ev) => {
                const c = detailRow.byContractor[ev.contractor_id];
                if (!c) return null;
                return (
                  <div key={ev.contractor_id} className="rounded border border-[#E2E8F0] p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[#0F172A]">
                        {ev.contractor_profile?.contractor_name || ev.contractor_id}
                      </span>
                      <div className="flex flex-wrap gap-1">
                        {(c.flags || []).map((f) => (
                          <StatusBadge key={f} status="Deviation" label={f} />
                        ))}
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <div><span className="text-[#64748B]">Quoted Qty: </span><strong>{c.contractor_quantity ?? '—'} {c.contractor_unit || ''}</strong></div>
                      <div><span className="text-[#64748B]">Quoted Rate: </span><strong>{formatMoney(c.contractor_rate, currency)}</strong></div>
                      <div><span className="text-[#64748B]">Submitted Amt: </span><strong>{formatMoney(c.submitted_amount, currency)}</strong></div>
                      <div><span className="text-[#64748B]">Computed Amt: </span><strong>{formatMoney(c.computed_amount, currency)}</strong></div>
                    </div>
                    {(c.flags || []).map((f) => (
                      BOQ_FLAG_DESCRIPTIONS[f] && (
                        <div key={f} className="text-[11px] text-[#B45309]">
                          <strong>{f}:</strong> {BOQ_FLAG_DESCRIPTIONS[f]}
                        </div>
                      )
                    ))}
                    {c.evidence?.length > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setDetailRow(null);
                          openEvidenceDrawer({
                            title: `BOQ Line Evidence — ${detailRow.item_number || detailRow.tender_boq_item_id}`,
                            requirement: detailRow.description,
                            observedValue: formatMoney(c.contractor_rate, currency),
                            status: c.flags?.[0] || c.matching_method,
                            flags: c.flags || [],
                            references: c.evidence,
                          });
                        }}
                        className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 font-medium text-[#2563EB] hover:bg-blue-50"
                      >
                        Open Evidence Drawer
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
