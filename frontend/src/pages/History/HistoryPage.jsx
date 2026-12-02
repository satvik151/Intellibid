import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { History } from 'lucide-react';
import { projectsApi } from '../../api';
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
import { formatDateTime } from '../../utils/formatters';

export function HistoryPage() {
  const { refreshProjects } = useWorkspace();
  const [entries, setEntries] = useState([]);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const projects = await refreshProjects();
        const histories = await Promise.all(
          projects.map(async (proj) => {
            const hist = await projectsApi.history(proj.project_id).catch(() => null);
            return { proj, hist };
          })
        );
        if (cancelled) return;

        const allRuns = [];
        const allEvents = [];
        histories.forEach(({ proj, hist }) => {
          if (!hist) return;
          const latestCriteriaVersion =
            hist.tender_analyses?.[0]?.criteria_version || 1;
          (hist.evaluation_runs || []).forEach((run) => {
            allRuns.push({
              ...run,
              project_id: proj.project_id,
              project_name: proj.name,
              latestCriteriaVersion,
            });
          });
          (hist.review_events || []).forEach((ev) => {
            allEvents.push({
              ...ev,
              project_id: proj.project_id,
              project_name: proj.name,
            });
          });
        });

        allRuns.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
        allEvents.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
        setEntries(allRuns);
        setEvents(allEvents);
      } catch (err) {
        if (!cancelled) setError(err);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [refreshProjects]);

  return (
    <div>
      <PageHeader
        title="Analysis & Human Audit History"
        subtitle="Inspect persisted evaluation snapshots and human reviewer events without triggering fresh Ollama inference."
      />

      {error && <ErrorBanner error={error} />}

      <NoticeBanner tone="info" title="Snapshot Preservation">
        Reopening a saved evaluation loads persisted PostgreSQL records immediately without calling local LLM inference and works even when Ollama is stopped.
      </NoticeBanner>

      {loading ? (
        <LoadingState message="Loading persisted analysis history..." />
      ) : entries.length === 0 ? (
        <EmptyState
          icon={History}
          title="No Saved Evaluation Runs"
          description="Evaluation runs will appear here once a project executes contractor evaluation."
        />
      ) : (
        <div className="space-y-4">
          <Card title={`Saved Analysis Runs (${entries.length})`} bodyClassName="p-0">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-4 py-2.5">Project</th>
                    <th className="px-4 py-2.5">Analysis ID</th>
                    <th className="px-4 py-2.5">Stage / Status</th>
                    <th className="px-4 py-2.5">Contractors</th>
                    <th className="px-4 py-2.5">Created</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {entries.map((run) => {
                    const prog = run.progress || {};
                    return (
                      <tr key={run.analysis_id}>
                        <td className="px-4 py-2.5 font-medium text-[#0F172A]">{run.project_name}</td>
                        <td className="px-4 py-2.5 font-mono text-[11px]">{run.analysis_id}</td>
                        <td className="px-4 py-2.5"><StatusBadge status={run.status} /></td>
                        <td className="px-4 py-2.5 tabular-nums">
                          {prog.completed_contractors ?? 0} ok · {prog.failed_contractors ?? 0} failed / {prog.total_contractors ?? 0}
                        </td>
                        <td className="px-4 py-2.5 text-[#64748B]">{formatDateTime(run.created_at)}</td>
                        <td className="px-4 py-2.5 text-right whitespace-nowrap">
                          <Link
                            to={`/projects/${run.project_id}/evaluation?analysisId=${run.analysis_id}`}
                            className="focus-ring inline-block rounded border border-[#E2E8F0] px-2.5 py-1 font-medium text-[#2563EB] hover:bg-blue-50 whitespace-nowrap"
                          >
                            Reopen Snapshot
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title={`Recent Human Review Audit Log (${events.length})`}>
            {events.length === 0 ? (
              <p className="text-xs text-[#64748B]">No human review overrides or stage unlocks recorded yet.</p>
            ) : (
              <ul className="divide-y divide-[#E2E8F0] text-xs">
                {events.slice(0, 25).map((ev) => (
                  <li key={ev.review_event_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div>
                      <span className="font-semibold text-[#0F172A]">{ev.project_name}</span>
                      <span className="mx-2 font-mono text-[11px] text-[#2563EB]">{ev.event_type}</span>
                      {ev.event_payload?.reviewer_notes && (
                        <span className="text-[#475569]">— {ev.event_payload.reviewer_notes}</span>
                      )}
                    </div>
                    <span className="text-[#64748B]">{formatDateTime(ev.created_at)}</span>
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
