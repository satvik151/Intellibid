import React from 'react';
import { RefreshCw } from 'lucide-react';
import { useWorkspace } from '../../context/WorkspaceContext';
import { API_BASE_URL } from '../../api/client';
import {
  Card,
  ErrorBanner,
  NoticeBanner,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';

export function SystemStatusPage() {
  const { health, healthError, healthLoading, refreshHealth } = useWorkspace();

  return (
    <div>
      <PageHeader
        title="System Readiness & Local Runtime Status"
        subtitle="Live diagnostic checks from the local IntelliBid FastAPI backend without exposing secrets or local filesystem paths."
        actions={
          <button
            type="button"
            onClick={refreshHealth}
            disabled={healthLoading}
            className="focus-ring inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#172554] hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${healthLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
            Refresh Status
          </button>
        }
      />

      {healthError && <ErrorBanner error={healthError} onRetry={refreshHealth} />}

      <NoticeBanner tone="info" title="Offline AI Resilience">
        Non-AI features (project browsing, document viewing, deterministic BOQ exploration, and saved analysis snapshots) remain available even when local Ollama inference is offline.
      </NoticeBanner>

      <Card title="Runtime Services & Supported Capabilities">
        <dl className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Backend API ({API_BASE_URL})</dt>
            <dd className="mt-1.5">
              <StatusBadge
                status={health ? health.status : 'failed'}
                label={health ? `Reachable (${health.status})` : 'Unavailable'}
              />
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">PostgreSQL Database</dt>
            <dd className="mt-1.5">
              <StatusBadge
                status={
                  health?.database_connected === true
                    ? 'ok'
                    : health?.database_connected === false
                      ? 'failed'
                      : 'Unknown'
                }
                label={
                  health?.database_connected === true
                    ? 'Connected'
                    : health?.database_connected === false
                      ? 'Disconnected'
                      : 'Unknown'
                }
              />
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Local Ollama AI</dt>
            <dd className="mt-1.5">
              <StatusBadge
                status={
                  health?.ollama_available === true
                    ? 'ok'
                    : health?.ollama_available === false
                      ? 'partial_success'
                      : 'Unknown'
                }
                label={
                  health?.ollama_available === true
                    ? `Ready (${health.llm_model || 'Configured'})`
                    : health?.ollama_available === false
                      ? 'Unavailable'
                      : 'Unknown'
                }
              />
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">OCR Capability (Tesseract)</dt>
            <dd className="mt-1.5">
              <StatusBadge
                status={
                  health?.ocr_available === true
                    ? 'ok'
                    : health?.ocr_available === false
                      ? 'partial_success'
                      : 'Unknown'
                }
                label={
                  health?.ocr_available === true
                    ? 'Enabled'
                    : health?.ocr_available === false
                      ? 'Disabled / Missing'
                      : 'Unknown'
                }
              />
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Configured LLM Model</dt>
            <dd className="mt-1 font-mono font-semibold text-[#0F172A]">
              {health?.llm_model || 'Unknown'}
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Embedding Runtime Backend</dt>
            <dd className="mt-1 font-mono font-semibold text-[#0F172A]">
              {health?.embedding_backend || 'Unknown'}
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Max Contractors / Project</dt>
            <dd className="mt-1 font-semibold tabular-nums">
              {health?.max_contractors_per_project ?? 'Unknown'}
            </dd>
          </div>
          <div className="rounded border border-[#E2E8F0] p-3">
            <dt className="text-[#64748B]">Supported Upload Extensions</dt>
            <dd className="mt-1 font-mono text-[11px] text-[#0F172A]">
              {health?.allowed_extensions?.length ? health.allowed_extensions.join(', ') : 'Unknown'}
            </dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}
