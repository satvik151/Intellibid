import React, { useEffect } from 'react';
import { AlertTriangle, CheckCircle2, Info, Lock, RefreshCw, X } from 'lucide-react';
import { getStatusTone } from '../../utils/formatters';

export function StatusBadge({ status, label, className = '' }) {
  const tone = getStatusTone(status);
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${tone.bg} ${tone.text} ${tone.border} ${className}`}
    >
      {label || tone.label}
    </span>
  );
}

export function Card({ title, subtitle, actions, children, className = '', bodyClassName = 'p-4' }) {
  return (
    <section className={`rounded-md border border-[#E2E8F0] bg-white shadow-2xs ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
          <div>
            {title && <h2 className="text-sm font-semibold text-[#0F172A]">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-[#64748B]">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

export function MetricCard({ title, value, subtitle, icon: Icon, tone = 'default' }) {
  const accent =
    tone === 'success'
      ? 'text-[#15803D]'
      : tone === 'warning'
        ? 'text-[#B45309]'
        : tone === 'error'
          ? 'text-[#B91C1C]'
          : tone === 'purple'
            ? 'text-[#7C3AED]'
            : 'text-[#0F172A]';
  return (
    <div className="rounded-md border border-[#E2E8F0] bg-white p-4 shadow-2xs">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-[#64748B]">{title}</span>
        {Icon && <Icon className="h-4 w-4 shrink-0 text-[#64748B]" aria-hidden="true" />}
      </div>
      <div className={`mt-2 text-lg font-semibold tabular-nums break-words ${accent}`}>{value}</div>
      {subtitle && <div className="mt-1 text-xs text-[#64748B]">{subtitle}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-[#0F172A]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-[#64748B]">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 no-print">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon: Icon = Info, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#CBD5E1] bg-white px-6 py-10 text-center">
      <Icon className="h-8 w-8 text-[#64748B]" aria-hidden="true" />
      <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">{title}</h3>
      {description && <p className="mt-1 max-w-md text-xs text-[#64748B]">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ error, title, onRetry, onDismiss }) {
  if (!error && !title) return null;
  const isLock = error?.isFinancialLocked || error?.code === 'FINANCIAL_STAGE_LOCKED';
  const msg = error?.message || (typeof error === 'string' ? error : 'Operation failed.');
  const code = error?.code;

  return (
    <div
      role="alert"
      className={`mb-4 flex flex-wrap items-start justify-between gap-3 rounded-md border px-4 py-3 text-sm ${
        isLock
          ? 'border-amber-300 bg-amber-50 text-amber-950'
          : 'border-red-300 bg-red-50 text-red-950'
      }`}
    >
      <div className="flex items-start gap-2.5">
        {isLock ? (
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" aria-hidden="true" />
        ) : (
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B91C1C]" aria-hidden="true" />
        )}
        <div>
          <div className="font-semibold">
            {title || (isLock ? 'Financial Stage Locked' : 'Action Could Not Be Completed')}
            {code && (
              <span className="ml-2 rounded bg-white/80 px-1.5 py-0.5 font-mono text-[11px] font-normal">
                {code}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs leading-relaxed">{msg}</p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="focus-ring inline-flex items-center gap-1 rounded border border-current/25 bg-white px-2.5 py-1 text-xs font-medium hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        )}
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss alert"
            className="focus-ring rounded p-1 hover:bg-black/5"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  );
}

export function NoticeBanner({ tone = 'info', title, children }) {
  const styles =
    tone === 'success'
      ? 'border-emerald-200 bg-emerald-50 text-emerald-950'
      : tone === 'warning'
        ? 'border-amber-200 bg-amber-50 text-amber-950'
        : 'border-blue-200 bg-blue-50 text-slate-900';
  const Icon = tone === 'success' ? CheckCircle2 : tone === 'warning' ? AlertTriangle : Info;
  return (
    <div className={`mb-4 flex items-start gap-2.5 rounded-md border px-4 py-3 text-xs ${styles}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        {title && <div className="font-semibold">{title}</div>}
        <div className={title ? 'mt-0.5 leading-relaxed' : 'leading-relaxed'}>{children}</div>
      </div>
    </div>
  );
}

export function LoadingState({ message = 'Loading data from IntelliBid backend...' }) {
  return (
    <div className="flex items-center gap-2.5 rounded-md border border-[#E2E8F0] bg-white px-4 py-8 text-sm text-[#64748B]">
      <RefreshCw className="h-4 w-4 animate-spin text-[#2563EB]" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function ModalDialog({ open, title, onClose, children, maxWidth = 'max-w-lg' }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose?.();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className={`w-full ${maxWidth} rounded-md border border-[#E2E8F0] bg-white shadow-xl`}>
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-4 py-3">
          <h2 className="text-sm font-semibold text-[#0F172A]">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="focus-ring rounded p-1 text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="max-h-[80vh] overflow-y-auto p-4">{children}</div>
      </div>
    </div>
  );
}
