import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  contractorsApi,
  documentsApi,
  evaluationApi,
  projectsApi,
  systemApi,
  tenderApi,
} from '../api';

const WorkspaceContext = createContext(null);

const TERMINAL_RUN_STATUSES = new Set(['completed', 'partial_success', 'failed']);

export function WorkspaceProvider({ children }) {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);
  const [healthLoading, setHealthLoading] = useState(true);

  const [projects, setProjects] = useState([]);
  const [projectsLoading, setProjectsLoading] = useState(false);

  const [activeProjectId, setActiveProjectId] = useState(null);
  const [bundle, setBundle] = useState({
    project: null,
    documents: [],
    contractors: [],
    tenderAnalysis: null,
    stages: null,
    history: null,
    selectedAnalysisId: null,
    analysisResult: null,
    activeProgress: null,
  });
  const [bundleLoading, setBundleLoading] = useState(false);
  const [bundleError, setBundleError] = useState(null);

  const [evidenceDrawer, setEvidenceDrawer] = useState({
    open: false,
    title: '',
    requirement: null,
    observedValue: null,
    status: null,
    explanation: '',
    flags: [],
    references: [],
    finding: null,
  });

  const bundleAbortRef = useRef(null);
  const pollTimerRef = useRef(null);
  const activeProjectIdRef = useRef(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    setHealthLoading(true);
    try {
      const data = await systemApi.health();
      setHealth(data);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(err);
    } finally {
      setHealthLoading(false);
    }
  }, []);

  const refreshProjects = useCallback(async () => {
    setProjectsLoading(true);
    try {
      const list = await projectsApi.list();
      setProjects(list || []);
      return list || [];
    } finally {
      setProjectsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    refreshProjects().catch(() => {});
  }, [refreshHealth, refreshProjects]);

  const loadAnalysisSnapshot = useCallback(async (analysisId, signal) => {
    if (!analysisId) return null;
    const res = await evaluationApi.get(analysisId, signal);
    setBundle((prev) => ({
      ...prev,
      selectedAnalysisId: analysisId,
      analysisResult: res,
    }));
    return res;
  }, []);

  const loadProjectBundle = useCallback(
    async (projectId, { preferredAnalysisId = null } = {}) => {
      if (!projectId) return;
      if (bundleAbortRef.current) {
        bundleAbortRef.current.abort();
      }
      stopPolling();

      const controller = new AbortController();
      bundleAbortRef.current = controller;
      const isProjectSwitch = activeProjectIdRef.current !== projectId;

      activeProjectIdRef.current = projectId;
      setActiveProjectId(projectId);
      setBundleLoading(true);
      setBundleError(null);

      if (isProjectSwitch) {
        setBundle({
          project: null,
          documents: [],
          contractors: [],
          tenderAnalysis: null,
          stages: null,
          history: null,
          selectedAnalysisId: preferredAnalysisId,
          analysisResult: null,
          activeProgress: null,
        });
      }

      try {
        const [project, documents, contractors, stages, history] = await Promise.all([
          projectsApi.get(projectId, controller.signal),
          documentsApi.list(projectId, controller.signal),
          contractorsApi.list(projectId, controller.signal),
          projectsApi.stages(projectId, controller.signal),
          projectsApi.history(projectId, controller.signal),
        ]);

        let tenderAnalysis = null;
        try {
          tenderAnalysis = await tenderApi.getLatest(projectId, controller.signal);
        } catch (err) {
          if (err?.status !== 404) throw err;
        }

        const runs = history?.evaluation_runs || [];
        const runningRun = runs.find((r) => !TERMINAL_RUN_STATUSES.has(r.status));
        const targetRunId = preferredAnalysisId || runningRun?.analysis_id || runs[0]?.analysis_id || null;

        let analysisResult = null;
        let activeProgress = null;
        if (targetRunId) {
          if (runningRun && runningRun.analysis_id === targetRunId) {
            activeProgress = await evaluationApi.progress(targetRunId, controller.signal);
            try {
              analysisResult = await evaluationApi.get(targetRunId, controller.signal);
            } catch {
              analysisResult = null;
            }
          } else {
            analysisResult = await evaluationApi.get(targetRunId, controller.signal);
            activeProgress = await evaluationApi.progress(targetRunId, controller.signal);
          }
        }

        if (controller.signal.aborted) return;

        setBundle({
          project,
          documents: documents || [],
          contractors: contractors || [],
          tenderAnalysis,
          stages,
          history,
          selectedAnalysisId: targetRunId,
          analysisResult,
          activeProgress,
        });
      } catch (err) {
        if (err?.code === 'REQUEST_ABORTED' || controller.signal.aborted) return;
        setBundleError(err);
      } finally {
        if (!controller.signal.aborted) {
          setBundleLoading(false);
        }
      }
    },
    [stopPolling]
  );

  // Single controlled polling loop whenever activeProgress is non-terminal
  const pollingRunId =
    bundle.activeProgress && !TERMINAL_RUN_STATUSES.has(bundle.activeProgress.status)
      ? bundle.activeProgress.analysis_id
      : null;

  useEffect(() => {
    stopPolling();
    if (!pollingRunId || !activeProjectId) return undefined;

    let cancelled = false;
    pollTimerRef.current = setInterval(async () => {
      if (cancelled) return;
      try {
        const prog = await evaluationApi.progress(pollingRunId);
        if (cancelled) return;
        setBundle((prev) => ({ ...prev, activeProgress: prog }));
        if (TERMINAL_RUN_STATUSES.has(prog.status)) {
          stopPolling();
          const [res, hist] = await Promise.all([
            evaluationApi.get(pollingRunId),
            projectsApi.history(activeProjectId),
          ]);
          if (!cancelled) {
            setBundle((prev) => ({
              ...prev,
              analysisResult: res,
              history: hist,
              selectedAnalysisId: pollingRunId,
            }));
          }
        }
      } catch {
        // Keep current state intact on transient poll error; next tick retries or user inspects
      }
    }, 2500);

    return () => {
      cancelled = true;
      stopPolling();
    };
  }, [pollingRunId, activeProjectId, stopPolling]);

  const openEvidenceDrawer = useCallback((payload) => {
    setEvidenceDrawer({
      open: true,
      title: payload.title || 'Evidence Inspection',
      requirement: payload.requirement || null,
      observedValue: payload.observedValue ?? null,
      status: payload.status || null,
      explanation: payload.explanation || '',
      flags: payload.flags || [],
      references: payload.references || [],
      finding: payload.finding || null,
    });
  }, []);

  const closeEvidenceDrawer = useCallback(() => {
    setEvidenceDrawer((prev) => ({ ...prev, open: false }));
  }, []);

  return (
    <WorkspaceContext.Provider
      value={{
        health,
        healthError,
        healthLoading,
        refreshHealth,
        projects,
        projectsLoading,
        refreshProjects,
        activeProjectId,
        bundle,
        bundleLoading,
        bundleError,
        loadProjectBundle,
        loadAnalysisSnapshot,
        setBundle,
        evidenceDrawer,
        openEvidenceDrawer,
        closeEvidenceDrawer,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error('useWorkspace must be used inside WorkspaceProvider.');
  }
  return ctx;
}
