import React, { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { FileUp, Lock, Search, UserPlus, Users } from 'lucide-react';
import { contractorsApi, documentsApi } from '../../api';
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
import { formatDateTime } from '../../utils/formatters';

export function ContractorsPage() {
  const { projectId } = useParams();
  const { bundle, health, loadProjectBundle } = useWorkspace();
  const { documents = [], contractors = [], tenderAnalysis, stages, history, analysisResult } = bundle;

  const maxContractors = health?.max_contractors_per_project || 25;
  const [name, setName] = useState('');
  const [search, setSearch] = useState('');
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const [uploadModal, setUploadModal] = useState({
    open: false,
    contractor: null,
    file: null,
    docType: 'bid',
    stageRestricted: false,
    uploading: false,
  });

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    setAdding(true);
    setError(null);
    setNotice(null);
    try {
      const created = await contractorsApi.create(projectId, { name: name.trim() });
      setName('');
      setNotice(`Registered contractor '${created.name}'.`);
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
    } finally {
      setAdding(false);
    }
  };

  const handleUploadForContractor = async (e) => {
    e.preventDefault();
    if (!uploadModal.file || !uploadModal.contractor) return;
    setUploadModal((p) => ({ ...p, uploading: true }));
    setError(null);
    try {
      await documentsApi.upload(projectId, {
        file: uploadModal.file,
        documentType: uploadModal.docType,
        contractorId: uploadModal.contractor.contractor_id,
        stageRestricted: uploadModal.stageRestricted,
      });
      setNotice(`Uploaded submission for '${uploadModal.contractor.name}'.`);
      setUploadModal({
        open: false,
        contractor: null,
        file: null,
        docType: 'bid',
        stageRestricted: false,
        uploading: false,
      });
      await loadProjectBundle(projectId);
    } catch (err) {
      setError(err);
      setUploadModal((p) => ({ ...p, uploading: false }));
    }
  };

  const evalByCid = Object.fromEntries(
    (analysisResult?.contractor_evaluations || []).map((ev) => [ev.contractor_id, ev])
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return q ? contractors.filter((c) => c.name.toLowerCase().includes(q)) : contractors;
  }, [contractors, search]);

  const latestRun = history?.evaluation_runs?.[0] || null;
  const limitReached = contractors.length >= maxContractors;

  return (
    <div>
      <PageHeader
        title={`Contractors & Submissions (${contractors.length} / ${maxContractors})`}
        subtitle="Register up to 25 participating contractors per tender and attach technical/financial proposals."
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

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && (
        <NoticeBanner tone="success" title="Contractor Registry Updated">
          {notice}
        </NoticeBanner>
      )}

      <Card title="Register Contractor" className="mb-4">
        <form onSubmit={handleAdd} className="flex flex-wrap items-center gap-3 text-xs">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={limitReached}
            placeholder={
              limitReached
                ? `Maximum limit of ${maxContractors} contractors reached`
                : 'Enter contractor or bidder legal name...'
            }
            aria-label="New contractor name"
            className="focus-ring min-w-[260px] flex-1 rounded border border-[#E2E8F0] px-3 py-2 disabled:bg-slate-100"
          />
          <button
            type="submit"
            disabled={adding || limitReached}
            className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
            {adding ? 'Adding...' : 'Add Contractor'}
          </button>
          <span className="text-[#64748B] tabular-nums">
            {contractors.length} of {maxContractors} slots used
          </span>
        </form>
      </Card>

      {contractors.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No Contractors Registered Yet"
          description="Add up to 25 contractors above and upload their technical or financial bid files to prepare for evaluation."
        />
      ) : (
        <Card
          title="Participating Contractors"
          actions={
            <div className="relative">
              <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter contractors..."
                aria-label="Filter contractors"
                className="focus-ring rounded border border-[#E2E8F0] py-1 pr-2.5 pl-8 text-xs"
              />
            </div>
          }
          bodyClassName="p-0"
        >
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                <tr>
                  <th className="px-4 py-2.5">Contractor Name</th>
                  <th className="px-4 py-2.5">Docs</th>
                  <th className="px-4 py-2.5">Parsing Status</th>
                  <th className="px-4 py-2.5">Financial Access</th>
                  <th className="px-4 py-2.5">Evaluation State</th>
                  <th className="px-4 py-2.5">Review Issues</th>
                  <th className="px-4 py-2.5">Registered</th>
                  <th className="px-4 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {filtered.map((ctr) => {
                  const ctrDocs = documents.filter((d) => d.contractor_id === ctr.contractor_id);
                  const hasFailedDoc = ctrDocs.some((d) => d.processing_status === 'failed');
                  const hasOcrDoc = ctrDocs.some((d) => d.processing_status === 'needs_ocr');
                  const hasLockedDoc = ctrDocs.some((d) => d.stage_restricted);
                  const ev = evalByCid[ctr.contractor_id];
                  const reviewIssues = ev
                    ? (ev.criterion_findings || []).filter((f) => f.requires_human_review).length
                    : 0;

                  const parseStatus = ctrDocs.length === 0
                    ? 'pending'
                    : hasFailedDoc
                      ? 'failed'
                      : hasOcrDoc
                        ? 'needs_ocr'
                        : 'completed';

                  return (
                    <tr key={ctr.contractor_id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-medium text-[#0F172A]">
                        <div>{ctr.name}</div>
                        <div className="font-mono text-[10px] text-[#64748B]">{ctr.contractor_id}</div>
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">{ctrDocs.length}</td>
                      <td className="px-4 py-2.5">
                        <StatusBadge status={parseStatus} label={ctrDocs.length ? parseStatus : 'No Docs'} />
                      </td>
                      <td className="px-4 py-2.5">
                        {hasLockedDoc ? (
                          <span className="inline-flex items-center gap-1 text-[#B45309]">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            Locked Financial Doc
                          </span>
                        ) : ctrDocs.length > 0 ? (
                          <span className="text-[#15803D]">Accessible</span>
                        ) : (
                          <span className="text-[#64748B]">—</span>
                        )}
                      </td>
                      <td className="px-4 py-2.5">
                        {ev ? <StatusBadge status={ev.evaluation_status} /> : <span className="text-[#64748B]">Not evaluated</span>}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">
                        {ev ? reviewIssues : '—'}
                      </td>
                      <td className="px-4 py-2.5 text-[#64748B]">{formatDateTime(ctr.created_at)}</td>
                      <td className="px-4 py-2.5 text-right whitespace-nowrap">
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              setUploadModal({
                                open: true,
                                contractor: ctr,
                                file: null,
                                docType: 'bid',
                                stageRestricted: false,
                                uploading: false,
                              })
                            }
                            className="focus-ring inline-flex items-center gap-1 rounded border border-[#E2E8F0] px-2.5 py-1 font-medium text-[#2563EB] hover:bg-blue-50"
                          >
                            <FileUp className="h-3 w-3" aria-hidden="true" />
                            Upload Bid
                          </button>
                          {ev && (
                            <Link
                              to={`/projects/${projectId}/technical?contractorId=${ctr.contractor_id}`}
                              className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 font-medium text-[#172554] hover:bg-slate-50"
                            >
                              Results
                            </Link>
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
        open={uploadModal.open}
        title={uploadModal.contractor ? `Upload Submission — ${uploadModal.contractor.name}` : 'Upload Submission'}
        onClose={() => setUploadModal((p) => ({ ...p, open: false }))}
      >
        <form onSubmit={handleUploadForContractor} className="space-y-3 text-xs">
          <div>
            <label className="block font-medium">Document Type</label>
            <select
              value={uploadModal.docType}
              onChange={(e) => setUploadModal((p) => ({ ...p, docType: e.target.value }))}
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-3 py-2"
            >
              <option value="bid">Contractor Bid / BOQ (.pdf, .xls, .xlsx, .csv)</option>
              <option value="supporting">Supporting Certificate / Experience / Financial Audit</option>
            </select>
          </div>
          <div>
            <label className="block font-medium">Select File *</label>
            <input
              type="file"
              required
              accept=".pdf,.xlsx,.xls,.csv"
              onChange={(e) => setUploadModal((p) => ({ ...p, file: e.target.files?.[0] || null }))}
              className="mt-1 block w-full text-xs"
            />
          </div>
          <label className="flex items-center gap-2 rounded border border-[#E2E8F0] bg-slate-50 px-3 py-2 font-medium">
            <input
              type="checkbox"
              checked={uploadModal.stageRestricted}
              onChange={(e) => setUploadModal((p) => ({ ...p, stageRestricted: e.target.checked }))}
            />
            Lock as stage-restricted financial submission until technical sign-off
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setUploadModal((p) => ({ ...p, open: false }))}
              className="focus-ring rounded border border-[#E2E8F0] px-3 py-1.5"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={uploadModal.uploading}
              className="focus-ring rounded bg-[#2563EB] px-4 py-1.5 font-medium text-white"
            >
              {uploadModal.uploading ? 'Uploading...' : 'Upload Document'}
            </button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
