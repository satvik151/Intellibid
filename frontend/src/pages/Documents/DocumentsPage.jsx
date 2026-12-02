import React, { useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Lock,
  RefreshCw,
  Table2,
  Upload,
} from 'lucide-react';
import { documentsApi, projectsApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import { FinancialLockBanner } from '../../components/layout/FinancialLockBanner';
import {
  Card,
  EmptyState,
  ErrorBanner,
  ModalDialog,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { DOCUMENT_ROLE_LABELS, formatBytes, formatDateTime } from '../../utils/formatters';

export function DocumentsPage() {
  const { projectId } = useParams();
  const { bundle, health, loadProjectBundle } = useWorkspace();
  const { documents = [], contractors = [], tenderAnalysis, stages, history } = bundle;

  const fileInputRef = useRef(null);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [docType, setDocType] = useState('tender');
  const [contractorId, setContractorId] = useState('');
  const [stageRestricted, setStageRestricted] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [importingSample, setImportingSample] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [actionNotice, setActionNotice] = useState(null);

  const [inspectModal, setInspectModal] = useState({
    open: false,
    loading: false,
    doc: null,
    parsed: null,
    workbook: null,
    error: null,
  });

  const contractorMap = Object.fromEntries(contractors.map((c) => [c.contractor_id, c.name]));
  const allowedExts = health?.allowed_extensions?.length
    ? health.allowed_extensions.join(',')
    : '.pdf,.xlsx,.xls,.csv';

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setActionError('Select a PDF, XLS, XLSX, or CSV document before uploading.');
      return;
    }
    setUploading(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const uploaded = await documentsApi.upload(projectId, {
        file: selectedFile,
        documentType: docType,
        contractorId: contractorId || null,
        stageRestricted,
      });
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      setActionNotice(
        uploaded.stage_restricted
          ? `Uploaded '${uploaded.original_filename}' as stage-restricted financial submission. Parsing and preview remain locked until financial stage unlock.`
          : `Uploaded and parsed '${uploaded.original_filename}' (${uploaded.processing_status}). Ingestion complete; run Tender Intelligence to extract requirements.`
      );
      await loadProjectBundle(projectId);
    } catch (err) {
      setActionError(err);
    } finally {
      setUploading(false);
    }
  };

  const handleImportRealWorld = async () => {
    setImportingSample(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const imported = await projectsApi.importRealWorldSample(projectId);
      setActionNotice(
        `Ingested ${imported.length} unmodified government procurement documents (JSBCCL/65/2026-27: 65SBD.pdf + BOQ_164128.xls).`
      );
      await loadProjectBundle(projectId);
    } catch (err) {
      setActionError(err);
    } finally {
      setImportingSample(false);
    }
  };

  const handleReprocess = async (docId) => {
    setProcessingId(docId);
    setActionError(null);
    try {
      await documentsApi.process(docId);
      await loadProjectBundle(projectId);
    } catch (err) {
      setActionError(err);
    } finally {
      setProcessingId(null);
    }
  };

  const handleAuthorizedFileAction = async (doc, mode) => {
    setActionError(null);
    try {
      const { blob, filename } = await documentsApi.downloadContent(doc.document_id);
      const url = URL.createObjectURL(blob);
      if (mode === 'view') {
        window.open(url, '_blank', 'noopener,noreferrer');
      } else {
        const a = document.createElement('a');
        a.href = url;
        a.download = filename || doc.original_filename;
        a.click();
      }
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (err) {
      setActionError(err);
    }
  };

  const openDocumentDetails = async (doc) => {
    setInspectModal({ open: true, loading: true, doc, parsed: null, workbook: null, error: null });
    try {
      const parsed = await documentsApi.parsed(doc.document_id);
      let workbook = parsed?.workbook_summary || doc.workbook_summary || null;
      if (!workbook && doc.document_type === 'boq') {
        try {
          workbook = await documentsApi.workbook(doc.document_id);
        } catch {
          workbook = null;
        }
      }
      setInspectModal({ open: true, loading: false, doc, parsed, workbook, error: null });
    } catch (err) {
      setInspectModal({ open: true, loading: false, doc, parsed: null, workbook: null, error: err });
    }
  };

  const latestRun = history?.evaluation_runs?.[0] || null;

  return (
    <div>
      <PageHeader
        title="Documents & Workbook Ingestion"
        subtitle="Upload digital/scanned PDFs, legacy BIFF8 .xls templates, .xlsx workbooks, and .csv schedules."
        actions={
          <button
            type="button"
            onClick={handleImportRealWorld}
            disabled={importingSample}
            className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#172554] hover:bg-slate-50 disabled:opacity-60"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
            {importingSample ? 'Importing JSBCCL/65/2026-27...' : 'Import Hospital Tender Corpus (JSBCCL/65/2026-27)'}
          </button>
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

      <FinancialLockBanner projectId={projectId} stages={stages} />

      {actionError && <ErrorBanner error={actionError} onDismiss={() => setActionError(null)} />}
      {actionNotice && (
        <NoticeBanner tone="success" title="Document Ingestion Update">
          {actionNotice}
        </NoticeBanner>
      )}

      <Card
        title="Upload Document"
        subtitle={`Allowed formats: ${allowedExts} · Max file size: 25 MB · Signature verified cleanly without macro execution`}
        className="mb-4"
      >
        <form onSubmit={handleUpload} className="space-y-3 text-xs">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const dropped = e.dataTransfer.files?.[0];
              if (dropped) setSelectedFile(dropped);
            }}
            className={`flex flex-col items-center justify-center rounded-md border-2 border-dashed px-4 py-6 text-center transition-colors ${
              dragOver
                ? 'border-[#2563EB] bg-blue-50/70'
                : 'border-[#CBD5E1] bg-slate-50/70 hover:bg-slate-50'
            }`}
          >
            <Upload className="h-6 w-6 text-[#64748B]" aria-hidden="true" />
            <div className="mt-2 font-medium text-[#0F172A]">
              {selectedFile
                ? `${selectedFile.name} (${formatBytes(selectedFile.size)})`
                : 'Drag and drop a tender PDF, .xls, .xlsx, or .csv file here'}
            </div>
            <label className="focus-ring mt-2 cursor-pointer rounded border border-[#E2E8F0] bg-white px-3 py-1 font-medium text-[#2563EB] hover:bg-slate-50">
              Choose File
              <input
                ref={fileInputRef}
                type="file"
                accept={allowedExts}
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="sr-only"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label htmlFor="doc-type" className="block font-medium text-[#0F172A]">
                Document Type
              </label>
              <select
                id="doc-type"
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-3 py-2"
              >
                <option value="tender">Tender Document (SBD / NIT / ITB)</option>
                <option value="boq">Bill of Quantities (BOQ)</option>
                <option value="bid">Contractor Bid / Priced Proposal</option>
                <option value="supporting">Supporting Certificate / Annexure</option>
              </select>
            </div>

            <div>
              <label htmlFor="doc-contractor" className="block font-medium text-[#0F172A]">
                Contractor Association (Optional)
              </label>
              <select
                id="doc-contractor"
                value={contractorId}
                onChange={(e) => setContractorId(e.target.value)}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-3 py-2"
              >
                <option value="">Employer / Project-Level Document</option>
                {contractors.map((c) => (
                  <option key={c.contractor_id} value={c.contractor_id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col justify-end">
              <label className="flex items-center gap-2 rounded border border-[#E2E8F0] bg-slate-50 px-3 py-2 font-medium text-[#0F172A]">
                <input
                  type="checkbox"
                  checked={stageRestricted}
                  onChange={(e) => setStageRestricted(e.target.checked)}
                />
                <Lock className="h-3.5 w-3.5 text-[#B45309]" aria-hidden="true" />
                Restrict Until Financial Stage Unlock
              </label>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={uploading}
              className="focus-ring rounded bg-[#2563EB] px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {uploading ? 'Uploading & Parsing...' : 'Upload & Process Document'}
            </button>
          </div>
        </form>
      </Card>

      {documents.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No Documents Uploaded Yet"
          description="Upload the tender PDF and optional XLS/XLSX/CSV BOQ documents above, or use the Hospital Tender import button to inspect genuine procurement documents."
        />
      ) : (
        <Card
          title={`Project Document Register (${documents.length})`}
          subtitle="Ingestion completion does not equal requirement extraction — inspect warnings or run Tender Intelligence next."
          bodyClassName="p-0"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                <tr>
                  <th className="px-4 py-2.5">Filename</th>
                  <th className="px-4 py-2.5">Format</th>
                  <th className="px-4 py-2.5">Type / Role</th>
                  <th className="px-4 py-2.5">Contractor</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Pages / Rows</th>
                  <th className="px-4 py-2.5">Financial Access</th>
                  <th className="px-4 py-2.5">Uploaded</th>
                  <th className="px-4 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {documents.map((doc) => {
                  const isWorkbook =
                    doc.workbook_summary ||
                    /\.(xlsx|xls|csv)$/i.test(doc.original_filename);
                  const rowOrPage = doc.workbook_summary
                    ? `${doc.workbook_summary.total_rows} rows (${doc.workbook_summary.work_item_count} items)`
                    : doc.page_count !== null
                      ? `${doc.page_count} pages`
                      : 'Unavailable';
                  return (
                    <tr key={doc.document_id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-[#0F172A]">{doc.original_filename}</div>
                        <div className="text-[11px] text-[#64748B]">{formatBytes(doc.size_bytes)}</div>
                        {doc.error_message && (
                          <div className="mt-1 flex items-center gap-1 text-[11px] text-[#B45309]">
                            <AlertCircle className="h-3 w-3 shrink-0" aria-hidden="true" />
                            <span>{doc.error_message}</span>
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#475569]">
                        {doc.detected_format || doc.media_type}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="capitalize font-medium">{doc.document_type}</div>
                        {doc.document_role && (
                          <div className="text-[11px] text-[#64748B]">
                            {DOCUMENT_ROLE_LABELS[doc.document_role] || doc.document_role}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-[#475569]">
                        {doc.contractor_id ? contractorMap[doc.contractor_id] || doc.contractor_id : 'Project / Employer'}
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge status={doc.processing_status} />
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">{rowOrPage}</td>
                      <td className="px-4 py-2.5">
                        {doc.stage_restricted ? (
                          <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-[#B45309]">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            Locked
                          </span>
                        ) : (
                          <span className="text-[#15803D]">Accessible</span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-[#64748B]">{formatDateTime(doc.created_at)}</td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="flex flex-wrap justify-end gap-1.5">
                          {doc.stage_restricted ? (
                            <Link
                              to={`/projects/${projectId}/stages`}
                              className="focus-ring inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-1 text-[11px] font-medium text-[#B45309]"
                            >
                              <Lock className="h-3 w-3" aria-hidden="true" />
                              Unlock Stage
                            </Link>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => openDocumentDetails(doc)}
                                className="focus-ring rounded border border-[#E2E8F0] px-2 py-1 text-[11px] font-medium hover:bg-slate-100"
                              >
                                Details
                              </button>
                              {isWorkbook && (
                                <Link
                                  to={`/projects/${projectId}/boq?docId=${doc.document_id}`}
                                  className="focus-ring inline-flex items-center gap-1 rounded border border-[#E2E8F0] px-2 py-1 text-[11px] font-medium text-[#2563EB] hover:bg-blue-50"
                                >
                                  <Table2 className="h-3 w-3" aria-hidden="true" />
                                  BOQ
                                </Link>
                              )}
                              <button
                                type="button"
                                onClick={() => handleAuthorizedFileAction(doc, 'view')}
                                title="Open original document"
                                className="focus-ring rounded border border-[#E2E8F0] p-1 text-[#475569] hover:bg-slate-100"
                              >
                                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleAuthorizedFileAction(doc, 'download')}
                                title="Download original document"
                                className="focus-ring rounded border border-[#E2E8F0] p-1 text-[#475569] hover:bg-slate-100"
                              >
                                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleReprocess(doc.document_id)}
                                disabled={processingId === doc.document_id}
                                title="Reprocess document"
                                className="focus-ring rounded border border-[#E2E8F0] p-1 text-[#475569] hover:bg-slate-100 disabled:opacity-50"
                              >
                                <RefreshCw
                                  className={`h-3.5 w-3.5 ${processingId === doc.document_id ? 'animate-spin' : ''}`}
                                  aria-hidden="true"
                                />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <ModalDialog
        open={inspectModal.open}
        title={inspectModal.doc ? `Processing Details — ${inspectModal.doc.original_filename}` : 'Document Details'}
        onClose={() => setInspectModal({ open: false, loading: false, doc: null, parsed: null, workbook: null, error: null })}
        maxWidth="max-w-3xl"
      >
        {inspectModal.loading && <p className="text-xs text-[#64748B]">Loading parsed structure...</p>}
        {inspectModal.error && <ErrorBanner error={inspectModal.error} />}
        {inspectModal.parsed && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded border border-[#E2E8F0] bg-slate-50 p-3 sm:grid-cols-4">
              <div>
                <div className="text-[#64748B]">Status</div>
                <div className="mt-1">
                  <StatusBadge status={inspectModal.parsed.processing_status} />
                </div>
              </div>
              <div>
                <div className="text-[#64748B]">Format</div>
                <div className="mt-1 font-mono font-medium">{inspectModal.parsed.detected_format || 'Unavailable'}</div>
              </div>
              <div>
                <div className="text-[#64748B]">Segments</div>
                <div className="mt-1 font-semibold tabular-nums">
                  {inspectModal.parsed.text_segments?.length || 0}
                </div>
              </div>
              <div>
                <div className="text-[#64748B]">Parser Version</div>
                <div className="mt-1 font-mono">{inspectModal.parsed.parser_version}</div>
              </div>
            </div>

            {inspectModal.parsed.parse_coverage &&
              Object.keys(inspectModal.parsed.parse_coverage).length > 0 && (
                <div>
                  <h3 className="mb-1.5 font-semibold text-[#0F172A]">PDF Page & OCR Coverage</h3>
                  <div className="grid grid-cols-2 gap-2 rounded border border-[#E2E8F0] p-3 sm:grid-cols-4">
                    <div>
                      <span className="text-[#64748B]">Total Pages: </span>
                      <strong>{inspectModal.parsed.parse_coverage.total_pages ?? 'N/A'}</strong>
                    </div>
                    <div>
                      <span className="text-[#64748B]">Extracted: </span>
                      <strong>{inspectModal.parsed.parse_coverage.extracted_pages ?? 'N/A'}</strong>
                    </div>
                    <div>
                      <span className="text-[#64748B]">OCR Pages: </span>
                      <strong>{inspectModal.parsed.parse_coverage.ocr_pages?.length ?? 0}</strong>
                    </div>
                    <div>
                      <span className="text-[#64748B]">Failed/OCR Needed: </span>
                      <strong>{inspectModal.parsed.parse_coverage.ocr_required_pages?.length ?? 0}</strong>
                    </div>
                  </div>
                </div>
              )}

            {inspectModal.workbook && (
              <div>
                <h3 className="mb-1.5 font-semibold text-[#0F172A]">Spreadsheet & Workbook Structure</h3>
                <div className="space-y-2 rounded border border-[#E2E8F0] p-3">
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <div><span className="text-[#64748B]">Role: </span><strong>{inspectModal.workbook.document_role}</strong></div>
                    <div><span className="text-[#64748B]">Sheets: </span><strong>{inspectModal.workbook.sheet_names?.join(', ')}</strong></div>
                    <div><span className="text-[#64748B]">Total Rows: </span><strong>{inspectModal.workbook.total_rows}</strong></div>
                    <div><span className="text-[#64748B]">Work Items: </span><strong>{inspectModal.workbook.work_item_count}</strong></div>
                    <div><span className="text-[#64748B]">Sections: </span><strong>{inspectModal.workbook.section_heading_count}</strong></div>
                    <div><span className="text-[#64748B]">Ambiguous: </span><strong>{inspectModal.workbook.ambiguous_row_count}</strong></div>
                    <div><span className="text-[#64748B]">Hidden Cols: </span><strong>{inspectModal.workbook.hidden_column_count}</strong></div>
                    <div><span className="text-[#64748B]">Merged Ranges: </span><strong>{inspectModal.workbook.merged_range_count}</strong></div>
                  </div>
                  {inspectModal.workbook.formula_limitation_note && (
                    <p className="rounded bg-amber-50 p-2 text-[11px] text-[#B45309]">
                      {inspectModal.workbook.formula_limitation_note}
                    </p>
                  )}
                </div>
              </div>
            )}

            {inspectModal.parsed.warnings?.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-semibold text-[#0F172A]">Parsing Warnings</h3>
                <ul className="list-disc space-y-1 pl-5 text-[#B45309]">
                  {inspectModal.parsed.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <h3 className="mb-1.5 font-semibold text-[#0F172A]">
                Parsed Segment Preview (First 12 of {inspectModal.parsed.text_segments?.length || 0})
              </h3>
              <div className="max-h-60 space-y-1.5 overflow-y-auto rounded border border-[#E2E8F0] p-2">
                {(inspectModal.parsed.text_segments || []).slice(0, 12).map((seg) => (
                  <div key={seg.segment_id} className="rounded bg-slate-50 p-2">
                    <div className="flex justify-between text-[11px] text-[#64748B]">
                      <span>{seg.kind}</span>
                      <span>
                        {seg.source?.page_no
                          ? `Page ${seg.source.page_no}`
                          : `${seg.source?.sheet_name || ''} Row ${seg.source?.row_start || ''}`}
                      </span>
                    </div>
                    <p className="mt-1 whitespace-pre-wrap text-[#0F172A]">{seg.text}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
