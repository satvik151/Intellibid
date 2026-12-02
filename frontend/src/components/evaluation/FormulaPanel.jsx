import React, { useState } from 'react';
import { Calculator } from 'lucide-react';
import { evaluationApi } from '../../api';
import { ErrorBanner, NoticeBanner, StatusBadge } from '../ui/Primitives';
import { formatMoney } from '../../utils/formatters';

export function FormulaPanel({
  formulas = [],
  formulaResults = [],
  analysisId = null,
  contractorId = null,
  currency = 'INR',
  onEvaluated = null,
  onInspectEvidence = null,
}) {
  const resultMap = Object.fromEntries((formulaResults || []).map((r) => [r.formula_id, r]));
  const [editingId, setEditingId] = useState(null);
  const [inputDraft, setInputDraft] = useState({});
  const [thresholdDraft, setThresholdDraft] = useState('');
  const [notesDraft, setNotesDraft] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  if (!formulas.length && !formulaResults.length) {
    return (
      <p className="text-xs text-[#64748B]">
        No structured algebraic formulas (e.g., Available Bid Capacity) were detected in this tender.
      </p>
    );
  }

  const startEditing = (spec, existingRes) => {
    const init = {};
    Object.keys(spec.variables || {}).forEach((k) => {
      init[k] = existingRes?.inputs_used?.[k] ?? '';
    });
    setInputDraft(init);
    setThresholdDraft(existingRes?.threshold_value ?? '');
    setNotesDraft('');
    setError(null);
    setEditingId(spec.formula_id);
  };

  const handleSubmit = async (e, formulaId) => {
    e.preventDefault();
    if (!analysisId || !contractorId) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await evaluationApi.evaluateFormula(
        analysisId,
        contractorId,
        formulaId,
        {
          inputs: inputDraft,
          threshold: thresholdDraft.trim() || null,
          reviewer_notes: notesDraft.trim() || null,
        }
      );
      setEditingId(null);
      if (onEvaluated) await onEvaluated(updated);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-3 text-xs">
      <NoticeBanner tone="info" title="Deterministic Safe AST Calculation">
        Formulas execute strictly inside the backend Decimal AST engine — never via browser eval(). Missing inputs remain <strong>Unresolved</strong> rather than coercing to zero.
      </NoticeBanner>
      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}

      {(formulas.length > 0 ? formulas : formulaResults).map((item) => {
        const res = resultMap[item.formula_id] || (item.inputs_used ? item : null);
        const isEditing = editingId === item.formula_id;
        const missing = res?.missing_inputs || [];

        return (
          <div
            key={item.formula_id}
            className="rounded-md border border-[#E2E8F0] bg-white p-4 space-y-3"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <Calculator className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                  <h3 className="text-sm font-semibold text-[#0F172A]">{item.name}</h3>
                </div>
                <div className="mt-1 font-mono text-xs font-semibold text-[#172554] bg-slate-50 inline-block rounded border border-[#E2E8F0] px-2 py-0.5">
                  {item.expression}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {res ? (
                  <StatusBadge
                    status={res.status}
                    label={res.status === 'Unknown' ? 'Unresolved' : res.status}
                  />
                ) : (
                  <StatusBadge status={item.review_status || 'draft'} />
                )}
                {item.source_references?.length > 0 && onInspectEvidence && (
                  <button
                    type="button"
                    onClick={() =>
                      onInspectEvidence({
                        title: `Formula Source — ${item.name}`,
                        requirement: item.expression,
                        explanation: item.notes || 'Extracted tender formula',
                        references: item.source_references,
                      })
                    }
                    className="focus-ring rounded border border-[#E2E8F0] px-2 py-1 font-medium text-[#2563EB] hover:bg-blue-50"
                  >
                    Source
                  </button>
                )}
              </div>
            </div>

            {item.variables && Object.keys(item.variables).length > 0 && (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {Object.entries(item.variables).map(([varKey, desc]) => (
                  <div key={varKey} className="rounded border border-[#E2E8F0] bg-slate-50 p-2">
                    <div className="font-mono font-semibold text-[#0F172A]">
                      {varKey}{' '}
                      <span className="font-normal text-[#64748B]">({item.unit || 'Decimal'})</span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-[#475569]">{desc}</div>
                    {res && (
                      <div className="mt-1 font-mono text-[11px] font-medium">
                        Value: {res.inputs_used?.[varKey] ?? 'Missing'}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {res && (
              <div className="grid grid-cols-1 gap-2 rounded border border-[#E2E8F0] bg-slate-50 p-3 sm:grid-cols-3">
                <div>
                  <div className="text-[#64748B]">Computed Result</div>
                  <div className="mt-0.5 font-semibold tabular-nums">
                    {res.computed_value !== null && res.computed_value !== undefined
                      ? item.unit === 'INR' || currency === 'INR'
                        ? formatMoney(res.computed_value, item.unit || currency)
                        : `${res.computed_value} ${item.unit || ''}`
                      : 'Unresolved'}
                  </div>
                </div>
                <div>
                  <div className="text-[#64748B]">Required Threshold ({item.comparison_operator || 'minimum'})</div>
                  <div className="mt-0.5 font-semibold tabular-nums">
                    {res.threshold_value !== null && res.threshold_value !== undefined
                      ? formatMoney(res.threshold_value, item.unit || currency)
                      : 'Not set'}
                  </div>
                </div>
                <div>
                  <div className="text-[#64748B]">Missing Inputs</div>
                  <div className="mt-0.5 font-medium text-[#7C3AED]">
                    {missing.length > 0 ? missing.join(', ') : 'None'}
                  </div>
                </div>
              </div>
            )}

            {item.notes && <p className="text-[11px] text-[#64748B]">{item.notes}</p>}

            {analysisId && contractorId && !isEditing && (
              <div>
                <button
                  type="button"
                  onClick={() => startEditing(item, res)}
                  className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1 font-medium text-[#172554] hover:bg-slate-50"
                >
                  Enter / Verify Variable Inputs (Backend AST)
                </button>
              </div>
            )}

            {isEditing && (
              <form
                onSubmit={(e) => handleSubmit(e, item.formula_id)}
                className="space-y-2.5 border-t border-[#E2E8F0] pt-3"
              >
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {Object.keys(item.variables || {}).map((varKey) => (
                    <div key={varKey}>
                      <label className="block font-medium text-[#0F172A]">
                        Variable {varKey}
                      </label>
                      <input
                        type="text"
                        value={inputDraft[varKey] ?? ''}
                        onChange={(e) =>
                          setInputDraft((prev) => ({ ...prev, [varKey]: e.target.value }))
                        }
                        placeholder="Leave blank if missing"
                        className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-2.5 py-1.5 font-mono"
                      />
                    </div>
                  ))}
                  <div>
                    <label className="block font-medium text-[#0F172A]">
                      Required Threshold ({item.unit || currency})
                    </label>
                    <input
                      type="text"
                      value={thresholdDraft}
                      onChange={(e) => setThresholdDraft(e.target.value)}
                      placeholder="Optional Decimal threshold"
                      className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-2.5 py-1.5 font-mono"
                    />
                  </div>
                </div>
                <div>
                  <label className="block font-medium text-[#0F172A]">Reviewer Reason / Source Note</label>
                  <input
                    type="text"
                    value={notesDraft}
                    onChange={(e) => setNotesDraft(e.target.value)}
                    placeholder="e.g., Audited FY25 balance sheet & Form 26AS verified"
                    className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-2.5 py-1.5"
                  />
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setEditingId(null)}
                    className="focus-ring rounded border border-[#E2E8F0] px-3 py-1"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="focus-ring rounded bg-[#2563EB] px-3 py-1 font-medium text-white"
                  >
                    {submitting ? 'Computing...' : 'Compute via Backend AST'}
                  </button>
                </div>
              </form>
            )}
          </div>
        );
      })}
    </div>
  );
}
