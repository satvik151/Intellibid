import React from 'react';
import { GitMerge, HelpCircle, CheckCircle2, XCircle } from 'lucide-react';
import { StatusBadge } from '../ui/Primitives';

const LEAF_STATUS_MAP = {
  Supported: { label: 'Pass', badge: 'Supported', Icon: CheckCircle2 },
  'Not Supported': { label: 'Fail', badge: 'Not Supported', Icon: XCircle },
  Unknown: { label: 'Unknown', badge: 'Unknown', Icon: HelpCircle },
};

function ConditionBranch({ node, depth = 0, leafResults = {}, onInspectEvidence }) {
  if (!node) return null;
  const isGroup = node.op === 'AND' || node.op === 'OR' || (node.children && node.children.length > 0);
  const resultEntry = node.field ? leafResults[node.field] : null;
  const leafMeta = LEAF_STATUS_MAP[resultEntry?.status] || null;

  return (
    <div
      className={`${depth > 0 ? 'ml-4 border-l-2 border-[#E2E8F0] pl-3' : ''} space-y-1.5 py-1 text-xs`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#E2E8F0] bg-white px-3 py-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded bg-[#14233D] px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
              {isGroup && <GitMerge className="h-3 w-3" aria-hidden="true" />}
              {node.op}
            </span>
            {node.field && <span className="font-semibold text-[#0F172A]">{node.field}</span>}
            {node.description && <span className="text-[#475569]">{node.description}</span>}
          </div>

          <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-[#64748B]">
            {node.expected_value && (
              <span>
                Expected: <strong className="text-[#0F172A]">{node.expected_value}</strong>{' '}
                {node.expected_unit || ''}
              </span>
            )}
            {(node.expected_min || node.expected_max) && (
              <span>
                Range:{' '}
                <strong className="text-[#0F172A]">
                  {node.expected_min ?? '—'} .. {node.expected_max ?? '—'}
                </strong>{' '}
                {node.expected_unit || ''}
              </span>
            )}
            {resultEntry?.observed_value !== undefined && resultEntry?.observed_value !== null && (
              <span>
                Observed: <strong className="text-[#0F172A]">{String(resultEntry.observed_value)}</strong>
              </span>
            )}
            {resultEntry?.reason && <span>Reason: {resultEntry.reason}</span>}
          </div>
        </div>

        <div className="flex items-center gap-2">
          {leafMeta ? (
            <StatusBadge status={leafMeta.badge} label={leafMeta.label} />
          ) : (
            !isGroup && <StatusBadge status="Unknown" label="Unknown" />
          )}
          {resultEntry?.evidence?.length > 0 && onInspectEvidence && (
            <button
              type="button"
              onClick={() =>
                onInspectEvidence({
                  title: `Condition: ${node.field || node.op}`,
                  requirement: node.expected_value || node.description,
                  observedValue: resultEntry.observed_value,
                  status: leafMeta?.label || 'Unknown',
                  explanation: resultEntry.reason || '',
                  references: resultEntry.evidence,
                })
              }
              className="focus-ring rounded border border-[#E2E8F0] px-2 py-0.5 text-[11px] font-medium text-[#2563EB] hover:bg-blue-50"
            >
              Evidence
            </button>
          )}
        </div>
      </div>

      {node.children && node.children.length > 0 && (
        <div className="space-y-1">
          {node.children.map((child, idx) => (
            <ConditionBranch
              key={`${depth}-${idx}-${child.op}-${child.field || ''}`}
              node={child}
              depth={depth + 1}
              leafResults={leafResults}
              onInspectEvidence={onInspectEvidence}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function ConditionTree({
  node,
  compositeStatus,
  leafResults = {},
  onInspectEvidence,
}) {
  if (!node) {
    return (
      <p className="text-xs text-[#64748B]">
        No structured multi-branch condition tree attached to this criterion.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      {compositeStatus && (
        <div className="flex items-center justify-between rounded border border-[#E2E8F0] bg-slate-50 px-3 py-2 text-xs">
          <span className="font-medium text-[#0F172A]">Composite Tree Evaluation Result</span>
          <StatusBadge status={compositeStatus} />
        </div>
      )}
      <ConditionBranch
        node={node}
        leafResults={leafResults}
        onInspectEvidence={onInspectEvidence}
      />
    </div>
  );
}
