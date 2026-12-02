import React, { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useParams } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  BarChart3,
  Briefcase,
  CheckSquare,
  ChevronRight,
  Clock,
  FileSpreadsheet,
  FileText,
  FolderKanban,
  GitBranch,
  History,
  LayoutDashboard,
  Lock,
  Menu,
  Printer,
  Scale,
  ShieldCheck,
  Table2,
  Users,
  X,
} from 'lucide-react';
import { useWorkspace } from '../../context/WorkspaceContext';
import { EvidenceDrawer } from '../evidence/EvidenceDrawer';
import { ErrorBanner, LoadingState, StatusBadge } from '../ui/Primitives';

function SidebarLink({ to, icon: Icon, label, end = false, onClick }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      className={({ isActive }) =>
        `focus-ring flex items-center gap-2.5 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
          isActive
            ? 'bg-[#2563EB] text-white'
            : 'text-slate-300 hover:bg-white/10 hover:text-white'
        }`
      }
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span className="truncate">{label}</span>
    </NavLink>
  );
}

export function AppShell() {
  const { projectId } = useParams();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const {
    health,
    healthError,
    healthLoading,
    bundle,
    bundleLoading,
    bundleError,
    loadProjectBundle,
  } = useWorkspace();

  const loadedProjectKeyRef = React.useRef('');
  useEffect(() => {
    if (!projectId) {
      loadedProjectKeyRef.current = '';
      return;
    }
    const searchParams = new URLSearchParams(location.search);
    const runParam = searchParams.get('analysisId') || '';
    const nextKey = `${projectId}:${runParam}`;
    if (loadedProjectKeyRef.current === nextKey) return;
    loadedProjectKeyRef.current = nextKey;
    loadProjectBundle(projectId, { preferredAnalysisId: runParam || null });
  }, [projectId, location.search, loadProjectBundle]);

  const activeProject = projectId && bundle.project?.project_id === projectId ? bundle.project : null;
  const currentStageLabel = projectId
    ? bundle.stages?.financial_stage_unlocked
      ? 'Financial Stage Unlocked'
      : bundle.tenderAnalysis?.tender_summary?.review_status === 'approved'
        ? 'Technical Evaluation Stage'
        : bundle.tenderAnalysis
          ? 'Criteria Review Stage'
          : 'Tender Ingestion Stage'
    : 'Workspace';

  const readinessTone = healthLoading
    ? 'queued'
    : health?.database_connected && health?.ollama_available
      ? 'ok'
      : health?.database_connected
        ? 'partial_success'
        : 'failed';
  const readinessText = healthLoading
    ? 'Checking...'
    : health?.database_connected && health?.ollama_available
      ? 'DB & Ollama Ready'
      : health?.database_connected
        ? 'DB Ready (Ollama Offline)'
        : 'Backend Offline';

  const closeMobile = () => setMobileOpen(false);

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#14233D] text-slate-100">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
        <div>
          <div className="text-base font-bold tracking-tight text-white">IntelliBid</div>
          <div className="text-[11px] text-slate-300">Construction Procurement Intelligence</div>
        </div>
        <button
          type="button"
          onClick={closeMobile}
          aria-label="Close navigation menu"
          className="focus-ring rounded p-1 text-slate-300 hover:bg-white/10 lg:hidden"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
        <div>
          <div className="mb-1.5 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Workspace
          </div>
          <nav className="space-y-0.5" aria-label="Global navigation">
            <SidebarLink to="/" icon={LayoutDashboard} label="Overview" end onClick={closeMobile} />
            <SidebarLink to="/projects" icon={FolderKanban} label="Projects" onClick={closeMobile} />
            <SidebarLink to="/history" icon={History} label="Analysis History" onClick={closeMobile} />
            <SidebarLink to="/system" icon={Activity} label="System Status" onClick={closeMobile} />
          </nav>
        </div>

        {projectId && (
          <div className="space-y-4 border-t border-white/10 pt-3">
            <div className="px-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Active Tender Project
              </div>
              <div className="mt-1 truncate text-xs font-semibold text-white">
                {activeProject ? activeProject.name : projectId}
              </div>
            </div>

            <div>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Setup & Ingestion
              </div>
              <nav className="space-y-0.5" aria-label="Project setup navigation">
                <SidebarLink to={`/projects/${projectId}`} icon={Briefcase} label="Project Overview" end onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/documents`} icon={FileText} label="Documents" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/boq`} icon={Table2} label="BOQ Explorer" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/contractors`} icon={Users} label="Contractors" onClick={closeMobile} />
              </nav>
            </div>

            <div>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Tender Governance
              </div>
              <nav className="space-y-0.5" aria-label="Tender governance navigation">
                <SidebarLink to={`/projects/${projectId}/tender`} icon={GitBranch} label="Tender Intelligence" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/criteria`} icon={CheckSquare} label="Requirements Review" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/stages`} icon={Lock} label="Stage Authorization" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/evaluation`} icon={Scale} label="Evaluation Hub" onClick={closeMobile} />
              </nav>
            </div>

            <div>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Comparison Domains
              </div>
              <nav className="space-y-0.5" aria-label="Comparison navigation">
                <SidebarLink to={`/projects/${projectId}/financial`} icon={BarChart3} label="Financial Analysis" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/boq-comparison`} icon={FileSpreadsheet} label="BOQ Comparison" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/technical`} icon={ShieldCheck} label="Technical Compliance" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/eligibility`} icon={CheckSquare} label="Eligibility & Docs" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/timeline`} icon={Clock} label="Timeline" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/commercial`} icon={Briefcase} label="Commercial Terms" onClick={closeMobile} />
              </nav>
            </div>

            <div>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Risks & Outputs
              </div>
              <nav className="space-y-0.5" aria-label="Audit navigation">
                <SidebarLink to={`/projects/${projectId}/risks`} icon={AlertOctagon} label="Risk Register" onClick={closeMobile} />
                <SidebarLink to={`/projects/${projectId}/reports`} icon={Printer} label="Printable Report" onClick={closeMobile} />
              </nav>
            </div>
          </div>
        )}
      </div>

      <div className="border-t border-white/10 px-4 py-3 text-[11px] text-slate-300">
        <div className="font-medium text-white">Local Single-User Workspace</div>
        <div className="mt-0.5 text-slate-400">
          {health?.llm_model ? `Model: ${health.llm_model}` : 'Local Ollama Inference'}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F7FB] text-[#0F172A]">
      <aside className="hidden w-64 shrink-0 border-r border-[#1e3254] lg:block no-print">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden no-print">
          <div className="w-64 shrink-0">{sidebarContent}</div>
          <div className="flex-1 bg-slate-950/50" onClick={closeMobile} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-white px-4 py-2.5 lg:px-6 no-print">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="focus-ring rounded p-1.5 text-[#0F172A] hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-xs text-[#64748B]">
              <Link to="/" className="hover:text-[#0F172A] font-medium">
                IntelliBid
              </Link>
              {activeProject && (
                <>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <Link
                    to={`/projects/${projectId}`}
                    className="max-w-[220px] truncate font-medium text-[#0F172A] hover:underline"
                  >
                    {activeProject.name}
                  </Link>
                </>
              )}
              <ChevronRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-[#172554]">
                {currentStageLabel}
              </span>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {projectId && (
              <Link
                to={`/projects/${projectId}/evaluation`}
                className="focus-ring rounded border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs font-medium text-[#172554] hover:bg-slate-50"
              >
                Open Evaluation Hub
              </Link>
            )}
            <Link
              to="/system"
              className="focus-ring inline-flex items-center gap-1.5"
              title={healthError ? healthError.message : 'View system readiness'}
            >
              <StatusBadge status={readinessTone} label={readinessText} />
            </Link>
          </div>
        </header>

        <main className="min-w-0 flex-1 p-4 lg:p-6 print-container">
          {healthError && (
            <ErrorBanner
              error={healthError}
              title="Backend Connection Unavailable"
            />
          )}
          {projectId && bundleError && (
            <ErrorBanner
              error={bundleError}
              title="Failed to Load Project Workspace"
              onRetry={() => loadProjectBundle(projectId)}
            />
          )}
          {projectId && bundleLoading && !activeProject ? (
            <LoadingState message={`Loading workspace for project ${projectId}...`} />
          ) : (
            <Outlet />
          )}
        </main>
      </div>
      <EvidenceDrawer />
    </div>
  );
}
