import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  FolderPlus,
  History,
  Layers,
  Users,
} from 'lucide-react';
import { contractorsApi, projectsApi, tenderApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  MetricCard,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { formatDateTime } from '../../utils/formatters';

export function OverviewPage() {
  const navigate = useNavigate();
  const { projects, projectsLoading, refreshProjects } = useWorkspace();
  const [summaries, setSummaries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    async function hydrate() {
      setLoading(true);
      setError(null);
      try {
        const list = await refreshProjects();
        const details = await Promise.all(
          list.map(async (proj) => {
            const [contractors, history, tender] = await Promise.all([
              contractorsApi.list(proj.project_id).catch(() => []),
              projectsApi.history(proj.project_id).catch(() => ({ evaluation_runs: [] })),
              tenderApi.getLatest(proj.project_id).catch(() => null),
            ]);
            return {
              ...proj,
              contractorCount: contractors.length,
              tenderStatus: tender?.tender_summary?.review_status || 'not_extracted',
              conflictCount:
                tender?.tender_summary?.tender_conflicts?.filter(
                  (c) => c.resolution_status !== 'resolved'
                ).length || 0,
              runs: history?.evaluation_runs || [],
            };
          })
        );
        if (!cancelled) setSummaries(details);
      } catch (err) {
        if (!cancelled) setError(err);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    hydrate();
    return () => {
      cancelled = true;
    };
  }, [refreshProjects]);

  const totalProjects = summaries.length;
  const awaitingReview = summaries.filter(
    (s) => s.tenderStatus === 'draft' || s.tenderStatus === 'not_extracted'
  ).length;
  const allRuns = summaries
    .flatMap((s) =>
      s.runs.map((r) => ({
        ...r,
        project_id: s.project_id,
        project_name: s.name,
      }))
    )
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  const activeRuns = allRuns.filter((r) => ['queued', 'evaluating'].includes(r.status)).length;
  const completedRuns = allRuns.filter((r) =>
    ['completed', 'partial_success'].includes(r.status)
  ).length;
  const totalContractors = summaries.reduce((acc, s) => acc + s.contractorCount, 0);
  const attentionProjects = summaries.filter(
    (s) => s.conflictCount > 0 || s.tenderStatus === 'draft'
  );

  return (
    <div>
      <PageHeader
        title="Procurement Intelligence Overview"
        subtitle="Real-time status across persisted tender projects, criteria reviews, and multi-contractor evaluations."
        actions={
          <button
            type="button"
            onClick={() => navigate('/projects?create=1')}
            className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
          >
            <FolderPlus className="h-4 w-4" aria-hidden="true" />
            Create Project
          </button>
        }
      />

      {error && <ErrorBanner error={error} />}

      {loading && projectsLoading ? (
        <LoadingState message="Loading persisted portfolio summary..." />
      ) : totalProjects === 0 ? (
        <EmptyState
          icon={Layers}
          title="No Tender Projects Created Yet"
          description="IntelliBid guides procurement evaluators from tender & BOQ ingestion through criteria approval, technical review, financial stage authorization, and auditable side-by-side comparison."
          action={
            <button
              type="button"
              onClick={() => navigate('/projects?create=1')}
              className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
            >
              <FolderPlus className="h-4 w-4" aria-hidden="true" />
              Create First Project
            </button>
          }
        />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard title="Total Projects" value={totalProjects} icon={Layers} />
            <MetricCard
              title="Awaiting Tender Review"
              value={awaitingReview}
              tone={awaitingReview > 0 ? 'warning' : 'success'}
              icon={Activity}
            />
            <MetricCard
              title="Active Evaluations"
              value={activeRuns}
              tone={activeRuns > 0 ? 'warning' : 'default'}
              icon={Activity}
            />
            <MetricCard
              title="Completed Evaluations"
              value={completedRuns}
              tone="success"
              icon={History}
            />
            <MetricCard title="Total Contractors" value={totalContractors} icon={Users} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card
              title="Projects Requiring Attention"
              subtitle="Draft criteria or open tender inconsistencies awaiting reviewer confirmation"
            >
              {attentionProjects.length === 0 ? (
                <p className="text-xs text-[#64748B]">
                  No unresolved tender conflicts or unapproved draft criteria across existing projects.
                </p>
              ) : (
                <ul className="divide-y divide-[#E2E8F0]">
                  {attentionProjects.map((proj) => (
                    <li key={proj.project_id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium text-[#0F172A]">{proj.name}</div>
                        <div className="text-xs text-[#64748B]">
                          {proj.category} · {proj.procurement_type} · Open conflicts: {proj.conflictCount}
                        </div>
                      </div>
                      <Link
                        to={`/projects/${proj.project_id}/criteria`}
                        className="focus-ring inline-flex shrink-0 items-center gap-1 rounded border border-[#E2E8F0] px-2.5 py-1 text-xs font-medium text-[#2563EB] hover:bg-slate-50"
                      >
                        Review
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card
              title="Recent Evaluation Runs"
              subtitle="Persisted analysis executions across projects"
              actions={
                <Link to="/history" className="text-xs font-medium text-[#2563EB] hover:underline">
                  View All History
                </Link>
              }
            >
              {allRuns.length === 0 ? (
                <p className="text-xs text-[#64748B]">
                  No contractor evaluations have been executed yet. Open a project to ingest tender documents and add contractors.
                </p>
              ) : (
                <ul className="divide-y divide-[#E2E8F0]">
                  {allRuns.slice(0, 6).map((run) => (
                    <li key={run.analysis_id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium text-[#0F172A]">
                          {run.project_name}
                        </div>
                        <div className="text-xs text-[#64748B]">
                          {run.analysis_id} · {formatDateTime(run.created_at)}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={run.status} />
                        <Link
                          to={`/projects/${run.project_id}/evaluation?analysisId=${run.analysis_id}`}
                          className="focus-ring rounded border border-[#E2E8F0] px-2.5 py-1 text-xs font-medium text-[#172554] hover:bg-slate-50"
                        >
                          Open
                        </Link>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
