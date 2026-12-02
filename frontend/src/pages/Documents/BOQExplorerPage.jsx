import React, { useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { ChevronDown, ChevronRight, Lock, Search, Table2 } from 'lucide-react';
import { documentsApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { DOCUMENT_ROLE_LABELS, formatMoney } from '../../utils/formatters';

export function BOQExplorerPage() {
  const { projectId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { bundle } = useWorkspace();
  const { project, documents = [] } = bundle;

  const workbookDocs = documents.filter(
    (d) =>
      d.document_type === 'boq' ||
      d.workbook_summary ||
      /\.(xlsx|xls|csv)$/i.test(d.original_filename)
  );

  const selectedDocId =
    searchParams.get('docId') || workbookDocs[0]?.document_id || '';
  const selectedDoc = workbookDocs.find((d) => d.document_id === selectedDocId) || null;

  const [workbook, setWorkbook] = useState(null);
  const [boqData, setBoqData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [section, setSection] = useState('');
  const [rowClass, setRowClass] = useState('work_item');
  const [missingRate, setMissingRate] = useState('all');
  const [specFilter, setSpecFilter] = useState('');
  const [pageSize, setPageSize] = useState(50);
  const [offset, setOffset] = useState(0);
  const [expandedIds, setExpandedIds] = useState(() => new Set());

  useEffect(() => {
    if (searchInput === debouncedSearch) return undefined;
    const t = setTimeout(() => {
      setDebouncedSearch(searchInput);
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput, debouncedSearch]);

  useEffect(() => {
    if (!selectedDocId || selectedDoc?.stage_restricted) {
      setWorkbook(null);
      return undefined;
    }
    const controller = new AbortController();
    documentsApi
      .workbook(selectedDocId, controller.signal)
      .then((wb) => setWorkbook(wb))
      .catch((err) => {
        if (err?.code !== 'REQUEST_ABORTED') setError(err);
      });
    return () => controller.abort();
  }, [selectedDocId, selectedDoc?.stage_restricted]);

  useEffect(() => {
    if (!selectedDocId || selectedDoc?.stage_restricted) {
      setBoqData(null);
      return undefined;
    }
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const page = await documentsApi.boq(
          selectedDocId,
          {
            offset,
            limit: pageSize,
            row_class: rowClass || undefined,
            search: debouncedSearch || undefined,
            section: section || undefined,
            missing_rate:
              missingRate === 'missing'
                ? 'true'
                : missingRate === 'priced'
                  ? 'false'
                  : undefined,
            spec: specFilter || undefined,
          },
          controller.signal
        );
        setBoqData(page);
      } catch (err) {
        if (err?.code !== 'REQUEST_ABORTED') setError(err);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    load();
    return () => controller.abort();
  }, [
    selectedDocId,
    selectedDoc?.stage_restricted,
    offset,
    pageSize,
    rowClass,
    debouncedSearch,
    section,
    missingRate,
    specFilter,
  ]);

  const toggleExpand = (id) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const currency = project?.currency || 'INR';
  const totalItems = boqData?.total_items || 0;
  const startIdx = totalItems === 0 ? 0 : offset + 1;
  const endIdx = Math.min(offset + pageSize, totalItems);

  return (
    <div>
      <PageHeader
        title="Native Bill of Quantities (BOQ) Explorer"
        subtitle="Server-side paginated inspection of .xls, .xlsx, and .csv workbooks with blank-vs-zero fidelity."
        actions={
          workbookDocs.length > 0 && (
            <select
              aria-label="Select BOQ workbook"
              value={selectedDocId}
              onChange={(e) => {
                setOffset(0);
                setSearchParams({ docId: e.target.value });
              }}
              className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium"
            >
              {workbookDocs.map((d) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.original_filename} ({d.document_role || d.document_type})
                </option>
              ))}
            </select>
          )
        }
      />

      {error && <ErrorBanner error={error} />}

      {workbookDocs.length === 0 ? (
        <EmptyState
          icon={Table2}
          title="No BOQ Workbooks Found"
          description="Upload an .xls, .xlsx, or .csv BOQ file in the Documents workspace to inspect sheets, sections, and itemized rates."
        />
      ) : selectedDoc?.stage_restricted ? (
        <Card>
          <div className="flex items-center gap-3 text-sm text-[#B45309]">
            <Lock className="h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <div className="font-semibold">Restricted Financial BOQ Locked</div>
              <p className="text-xs">
                This workbook is locked pending authorized transition in Stage Authorization.
              </p>
            </div>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          {workbook?.document_role === 'employer_template' && (
            <NoticeBanner tone="warning" title="Blank Employer Template Notice">
              Employer-issued BOQ template — contractor rates have not been submitted. Unentered rate
              cells display as <strong>Not entered</strong> rather than a genuine ₹0.00 quotation.
            </NoticeBanner>
          )}

          {workbook && (
            <Card>
              <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4 lg:grid-cols-6">
                <div>
                  <div className="text-[#64748B]">Workbook Role</div>
                  <div className="mt-0.5 font-semibold">
                    {DOCUMENT_ROLE_LABELS[workbook.document_role] || workbook.document_role}
                  </div>
                </div>
                <div>
                  <div className="text-[#64748B]">Format & Sheets</div>
                  <div className="mt-0.5 font-medium">
                    {workbook.detected_format} · {workbook.sheet_names?.join(', ')}
                  </div>
                </div>
                <div>
                  <div className="text-[#64748B]">Total Rows</div>
                  <div className="mt-0.5 font-semibold tabular-nums">{workbook.total_rows}</div>
                </div>
                <div>
                  <div className="text-[#64748B]">Work Items</div>
                  <div className="mt-0.5 font-semibold tabular-nums">{workbook.work_item_count}</div>
                </div>
                <div>
                  <div className="text-[#64748B]">Section Headings</div>
                  <div className="mt-0.5 font-semibold tabular-nums">{workbook.section_heading_count}</div>
                </div>
                <div>
                  <div className="text-[#64748B]">Hidden Cols / Ambiguous</div>
                  <div className="mt-0.5 font-semibold tabular-nums">
                    {workbook.hidden_column_count} / {workbook.ambiguous_row_count}
                  </div>
                </div>
              </div>
              {workbook.formula_limitation_note && (
                <p className="mt-2 border-t border-[#E2E8F0] pt-2 text-[11px] text-[#64748B]">
                  {workbook.formula_limitation_note}
                </p>
              )}
            </Card>
          )}

          <Card>
            <div className="grid grid-cols-1 gap-2.5 text-xs md:grid-cols-5">
              <div className="relative md:col-span-2">
                <Search
                  className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#64748B]"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search item number, description, or section..."
                  aria-label="Search BOQ rows"
                  className="focus-ring w-full rounded border border-[#E2E8F0] py-1.5 pr-3 pl-8"
                />
              </div>

              <select
                value={rowClass}
                onChange={(e) => {
                  setOffset(0);
                  setRowClass(e.target.value);
                }}
                aria-label="Filter row classification"
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
              >
                <option value="">All Row Types</option>
                <option value="work_item">Work Items Only</option>
                <option value="section_heading">Section Headings</option>
                <option value="subtotal">Subtotals</option>
                <option value="grand_total">Grand Totals</option>
                <option value="requires_review">Requires Review</option>
              </select>

              <select
                value={missingRate}
                onChange={(e) => {
                  setOffset(0);
                  setMissingRate(e.target.value);
                }}
                aria-label="Filter rate availability"
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1.5"
              >
                <option value="all">All Rate States</option>
                <option value="missing">Blank / Missing Rate Only</option>
                <option value="priced">Entered Rate Only</option>
              </select>

              <input
                type="text"
                value={specFilter}
                onChange={(e) => {
                  setOffset(0);
                  setSpecFilter(e.target.value);
                }}
                placeholder="Spec filter (e.g. M30, Fe500D, 12 mm)"
                aria-label="Filter specification token"
                className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1.5"
              />
            </div>

            {boqData?.sections?.length > 0 && (
              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
                <label htmlFor="boq-section-filter" className="text-[#64748B]">
                  Section:
                </label>
                <select
                  id="boq-section-filter"
                  value={section}
                  onChange={(e) => {
                    setOffset(0);
                    setSection(e.target.value);
                  }}
                  className="focus-ring max-w-md rounded border border-[#E2E8F0] bg-white px-2.5 py-1"
                >
                  <option value="">All Sections ({boqData.sections.length})</option>
                  {boqData.sections.map((sec) => (
                    <option key={sec} value={sec}>
                      {sec}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </Card>

          {loading ? (
            <LoadingState message="Fetching paginated BOQ slice..." />
          ) : (
            <Card
              title={`BOQ Rows (${startIdx}–${endIdx} of ${totalItems})`}
              actions={
                <div className="flex items-center gap-2 text-xs">
                  <label htmlFor="boq-page-size" className="text-[#64748B]">
                    Rows/page
                  </label>
                  <select
                    id="boq-page-size"
                    value={pageSize}
                    onChange={(e) => {
                      setOffset(0);
                      setPageSize(Number(e.target.value));
                    }}
                    className="focus-ring rounded border border-[#E2E8F0] bg-white px-2 py-1"
                  >
                    {[25, 50, 100, 200].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - pageSize))}
                    className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + pageSize >= totalItems}
                    onClick={() => setOffset(offset + pageSize)}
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
                      <th className="px-3 py-2.5">Source Row</th>
                      <th className="px-3 py-2.5">Item No.</th>
                      <th className="px-3 py-2.5">Section & Full Description</th>
                      <th className="px-3 py-2.5 text-right">Qty</th>
                      <th className="px-3 py-2.5">Unit</th>
                      <th className="px-3 py-2.5 text-right">Rate ({currency})</th>
                      <th className="px-3 py-2.5 text-right">Cached Amount</th>
                      <th className="px-3 py-2.5">Words / Class</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0] bg-white">
                    {(boqData?.items || []).map((item) => {
                      const src = item.source_references?.[0];
                      const isExpanded = expandedIds.has(item.boq_item_id);
                      const isLong = item.description.length > 140;
                      const isBlankRateDisplay =
                        item.is_blank_rate || (item.estimated_rate === null && !item.is_zero_rate);
                      const rateDisplay = item.is_zero_rate
                        ? formatMoney('0', currency)
                        : isBlankRateDisplay
                          ? 'Not entered'
                          : formatMoney(item.estimated_rate, currency);

                      return (
                        <tr key={item.boq_item_id} className="align-top hover:bg-slate-50">
                          <td className="px-3 py-2.5 font-mono text-[11px] text-[#64748B] whitespace-nowrap">
                            {src ? `${src.sheet_name || ''} R${src.row_start || ''}` : 'N/A'}
                          </td>
                          <td className="px-3 py-2.5 font-medium whitespace-nowrap">
                            {item.composite_item_id || item.item_number || '—'}
                          </td>
                          <td className="max-w-md px-3 py-2.5">
                            {item.section_path && (
                              <div className="mb-0.5 text-[11px] font-medium text-[#64748B]">
                                {item.section_path}
                              </div>
                            )}
                            <div className="text-[#0F172A] whitespace-pre-wrap">
                              {isLong && !isExpanded
                                ? `${item.description.slice(0, 140)}...`
                                : item.description}
                            </div>
                            {isLong && (
                              <button
                                type="button"
                                onClick={() => toggleExpand(item.boq_item_id)}
                                className="focus-ring mt-1 inline-flex items-center gap-0.5 text-[11px] font-medium text-[#2563EB] hover:underline"
                              >
                                {isExpanded ? (
                                  <>
                                    <ChevronDown className="h-3 w-3" aria-hidden="true" />
                                    Collapse
                                  </>
                                ) : (
                                  <>
                                    <ChevronRight className="h-3 w-3" aria-hidden="true" />
                                    Expand Full Description
                                  </>
                                )}
                              </button>
                            )}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            {item.quantity ?? '—'}
                          </td>
                          <td className="px-3 py-2.5">{item.unit || '—'}</td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            <span
                              className={
                                isBlankRateDisplay && item.row_classification === 'work_item'
                                  ? 'text-[#B45309] italic'
                                  : 'font-medium'
                              }
                            >
                              {rateDisplay}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            {formatMoney(item.cached_amount ?? item.estimated_amount, currency, {
                              emptyLabel: '—',
                            })}
                          </td>
                          <td className="px-3 py-2.5">
                            <StatusBadge status={item.row_classification} />
                            {item.amount_in_words && (
                              <div className="mt-1 text-[11px] text-[#64748B]">
                                {item.amount_in_words}
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
