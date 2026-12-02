import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowRight,
  CheckSquare,
  FileText,
  GitBranch,
  Lock,
  Pencil,
  Scale,
  Users,
} from 'lucide-react';
import { projectsApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import { GuidedWorkflowBar } from '../../components/layout/GuidedWorkflowBar';
import { FinancialLockBanner } from '../../components/layout/FinancialLockBanner';
import {
  Card,
  ErrorBanner,
  MetricCard,
  ModalDialog,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatDateTime } from '../../utils/formatters';

export function ProjectOverviewPage() {
  const { projectId } = useParams();
  const { bundle, loadProjectBundle, refreshProjects } = useWorkspace();
  const { project, documents, contractors, tenderAnalysis, stages, history, analysisResult } = bundle;

  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState(null);

  if (!project) return null;

  const openEdit = () => {
    setEditName(project.name);
    setEditDesc(project.description || '');
    setEditError(null);
    setEditOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setEditError(null);
    try {
      await projectsApi.update(projectId, {
        name: editName.trim(),
        description: editDesc.trim() || null,
      });
      await Promise.all([loadProjectBundle(projectId), refreshProjects()]);
      setEditOpen(false);
    } catch (err) {
      setEditError(err);
    } finally {
      setSaving(false);
    }
  };

  const latestRun = history?.evaluation_runs?.[0] || null;
  const openConflicts =
    tenderAnalysis?.tender_summary?.tender_conflicts?.filter(
      (c) => c.resolution_status !== 'resolved'
    ).length || 0;
  const unreviewedCriteria =
    tenderAnalysis?.tender_summary?.criteria?.filter((c) => c.review_status === 'draft').length || 0;

  let nextAction = {
    title: 'Upload Tender & BOQ Documents',
    desc: 'Ingest the tender PDF and Excel/CSV BOQ sheets to start extraction.',
    to: `/projects/${projectId}/documents`,
    cta: 'Go to Documents',
  };
  if (documents.some((d) => d.document_type === 'tender' || d.document_type === 'boq') && !tenderAnalysis) {
    nextAction = {
      title: 'Run Tender Intelligence Extraction',
      desc: 'Extract tender criteria, conflicts, formulas, equipment, personnel, and evaluation stages.',
      to: `/projects/${projectId}/tender`,
      cta: 'Analyze Tender',
    };
  } else if (tenderAnalysis && tenderAnalysis.tender_summary?.review_status !== 'approved') {
    nextAction = {
      title: 'Review & Approve Tender Criteria',
      desc: `${openConflicts} open conflict(s) and ${unreviewedCriteria} draft criterion/criteria await reviewer verification.`,
      to: `/projects/${projectId}/criteria`,
      cta: 'Review Requirements',
    };
  } else if (contractors.length === 0) {
    nextAction = {
      title: 'Register Contractors & Upload Bids',
      desc: 'Add up to 25 bidding contractors and upload their technical/financial proposals.',
      to: `/projects/${projectId}/contractors`,
      cta: 'Add Contractors',
    };
  } else if (!latestRun) {
    nextAction = {
      title: 'Run Contractor Evaluation',
      desc: 'Execute deterministic + hybrid semantic evaluation against approved tender requirements.',
      to: `/projects/${projectId}/evaluation`,
      cta: 'Open Evaluation Hub',
    };
  } else if (stages && !stages.financial_stage_unlocked && (stages.restricted_document_ids?.length || 0) > 0) {
    nextAction = {
      title: 'Authorize Financial Stage Unlock',
      desc: 'Confirm technical responsiveness completion before opening restricted financial bids.',
      to: `/projects/${projectId}/stages`,
      cta: 'Manage Financial Lock',
    };
  }

  return (
    <div>
      <PageHeader
        title={project.name}
        subtitle={`${project.category} · ${project.procurement_type} procurement · Currency: ${project.currency} · Created ${formatDateTime(project.created_at)}`}
        actions={
          <>
            <button
              type="button"
              onClick={openEdit}
              className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-50"
            >
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              Edit Details
            </button>
            <Link
              to={nextAction.to}
              className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
            >
              {nextAction.cta}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </>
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

      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          title="Uploaded Documents"
          value={documents.length}
          subtitle={`${documents.filter((d) => d.processing_status === 'completed').length} parsed`}
          icon={FileText}
        />
        <MetricCard
          title="Tender Criteria"
          value={tenderAnalysis ? tenderAnalysis.tender_summary.criteria.length : 'Not Extracted'}
          subtitle={
            tenderAnalysis
              ? `Review: ${tenderAnalysis.tender_summary.review_status}`
              : 'Pending extraction'
          }
          tone={tenderAnalysis?.tender_summary?.review_status === 'approved' ? 'success' : 'warning'}
          icon={CheckSquare}
        />
        <MetricCard
          title="Registered Contractors"
          value={`${contractors.length} / 25`}
          subtitle={`${documents.filter((d) => d.contractor_id).length} contractor docs`}
          icon={Users}
        />
        <MetricCard
          title="Latest Evaluation"
          value={latestRun ? latestRun.status : 'Not Run'}
          subtitle={latestRun ? `Run ${latestRun.analysis_id}` : 'Approve criteria first'}
          tone={latestRun?.status === 'completed' ? 'success' : 'default'}
          icon={Scale}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Recommended Next Action" className="lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-[#172554]">{nextAction.title}</h3>
              <p className="mt-1 text-xs text-[#64748B]">{nextAction.desc}</p>
              {project.description && (
                <p className="mt-3 border-t border-[#E2E8F0] pt-2 text-xs text-[#475569]">
                  <span className="font-semibold text-[#0F172A]">Project Notes: </span>
                  {project.description}
                </p>
              )}
            </div>
            <Link
              to={nextAction.to}
              className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              {nextAction.cta}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </Card>

        <Card title="Stage & Review Readiness">
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#64748B]">Tender Analysis</dt>
              <dd>
                <StatusBadge status={tenderAnalysis?.status || 'draft'} label={tenderAnalysis ? tenderAnalysis.status : 'Pending'} />
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#64748B]">Open Conflicts</dt>
              <dd className="font-semibold tabular-nums">{openConflicts}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#64748B]">Draft Criteria</dt>
              <dd className="font-semibold tabular-nums">{unreviewedCriteria}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#64748B]">Financial Access</dt>
              <dd className="flex items-center gap-1 font-medium">
                {stages?.financial_stage_unlocked ? (
                  <StatusBadge status="completed" label="Unlocked" />
                ) : (
                  <span className="inline-flex items-center gap-1 text-[#B45309]">
                    <Lock className="h-3 w-3" aria-hidden="true" />
                    Locked
                  </span>
                )}
              </dd>
            </div>
            {analysisResult && (
              <div className="flex justify-between gap-2 border-t border-[#E2E8F0] pt-2">
                <dt className="text-[#64748B]">Findings Tracked</dt>
                <dd className="font-semibold tabular-nums">
                  {analysisResult.contractor_evaluations.reduce(
                    (acc, ev) => acc + (ev.criterion_findings?.length || 0),
                    0
                  )}
                </dd>
              </div>
            )}
          </dl>
        </Card>
      </div>

      <ModalDialog open={editOpen} title="Edit Project Metadata" onClose={() => setEditOpen(false)}>
        <form onSubmit={handleSave} className="space-y-3 text-xs">
          {editError && <ErrorBanner error={editError} />}
          <div>
            <label htmlFor="edit-proj-name" className="block font-medium text-[#0F172A]">
              Project Name *
            </label>
            <input
              id="edit-proj-name"
              required
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
            />
          </div>
          <div>
            <label htmlFor="edit-proj-desc" className="block font-medium text-[#0F172A]">
              Description
            </label>
            <textarea
              id="edit-proj-desc"
              rows={3}
              value={editDesc}
              onChange={(e) => setEditDesc(e.target.value)}
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setEditOpen(false)}
              className="focus-ring rounded border border-[#E2E8F0] px-3 py-1.5 font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="focus-ring rounded bg-[#2563EB] px-4 py-1.5 font-medium text-white"
            >
              {saving ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
