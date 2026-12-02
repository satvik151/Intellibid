/**
 * Centralized formatting and procurement status helpers.
 * Preserves Decimal string precision without converting monetary values to JS floats.
 */

export const FROZEN_SCOPE_PRECEDENCE = ['Excluded', 'Partial', 'Unclear', 'Included'];

export const PROJECT_CATEGORIES = [
  'Roads and highways',
  'Bridges',
  'Dams',
  'Hospitals',
  'Schools',
  'Residential buildings',
  'Commercial buildings',
  'Water infrastructure',
  'Other civil infrastructure',
];

function groupIndianDigits(intDigits) {
  if (intDigits.length <= 3) return intDigits;
  const lastThree = intDigits.slice(-3);
  const rest = intDigits.slice(0, -3);
  const pairs = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',');
  return `${pairs},${lastThree}`;
}

function groupStandardDigits(intDigits) {
  return intDigits.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

/**
 * Format a numeric/Decimal string cleanly while preserving exact precision.
 * Distinguishes null/undefined/"" ("Unavailable") from explicit "0" / 0.
 */
export function formatMoney(value, currency = 'INR', { emptyLabel = 'Unavailable' } = {}) {
  if (value === null || value === undefined || value === '') {
    return emptyLabel;
  }
  const raw = String(value).trim();
  if (!raw || !/^[+-]?\d+(\.\d+)?$/.test(raw)) {
    return raw || emptyLabel;
  }
  const negative = raw.startsWith('-');
  const unsigned = raw.replace(/^[+-]/, '');
  const [intPartRaw, fracPart] = unsigned.split('.');
  const intPart = intPartRaw.replace(/^0+(?=\d)/, '') || '0';
  const groupedInt =
    currency === 'INR' ? groupIndianDigits(intPart) : groupStandardDigits(intPart);
  const formattedDecimals =
    fracPart !== undefined ? fracPart.padEnd(2, '0') : '00';
  const sign = negative ? '-' : '';
  const prefix = currency === 'INR' ? '₹' : `${currency} `;
  return `${sign}${prefix}${groupedInt}.${formattedDecimals}`;
}

/**
 * Format compact Crore number strictly for chart axes (never replace authoritative table strings).
 */
export function formatCompactCrore(value) {
  if (value === null || value === undefined || value === '') return 'Unavailable';
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  if (Math.abs(num) >= 1e7) {
    return `₹${(num / 1e7).toFixed(2)} Cr`;
  }
  if (Math.abs(num) >= 1e5) {
    return `₹${(num / 1e5).toFixed(2)} L`;
  }
  return formatMoney(value, 'INR');
}

export function formatNumber(value, emptyLabel = 'Unavailable') {
  if (value === null || value === undefined || value === '') return emptyLabel;
  return String(value);
}

export function formatPercent(value, emptyLabel = 'Unavailable') {
  if (value === null || value === undefined || value === '') return emptyLabel;
  const raw = String(value).trim();
  return `${raw}%`;
}

export function formatDateTime(value) {
  if (!value) return 'Unavailable';
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return String(value);
  return dt.toLocaleString('en-IN', {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return 'Unavailable';
  const num = Number(bytes);
  if (!Number.isFinite(num) || num < 0) return 'Unavailable';
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

export function getStatusTone(status) {
  const s = String(status || '').trim();
  switch (s) {
    case 'Included':
    case 'Meets Requirement':
    case 'Supported':
    case 'completed':
    case 'approved':
    case 'resolved':
    case 'ok':
      return {
        bg: 'bg-emerald-50',
        text: 'text-[#15803D]',
        border: 'border-emerald-200',
        label: s,
      };
    case 'Partial':
    case 'partial_success':
    case 'modified':
    case 'acknowledged':
    case 'awaiting_review':
    case 'needs_ocr':
    case 'evaluating':
    case 'processing':
    case 'queued':
    case 'draft':
    case 'manual':
      return {
        bg: 'bg-amber-50',
        text: 'text-[#B45309]',
        border: 'border-amber-200',
        label: s,
      };
    case 'Excluded':
    case 'Deviation':
    case 'Not Supported':
    case 'failed':
    case 'high':
    case 'removed':
    case 'degraded':
      return {
        bg: 'bg-red-50',
        text: 'text-[#B91C1C]',
        border: 'border-red-200',
        label: s,
      };
    case 'Unclear':
    case 'Insufficient Evidence':
    case 'Requires Review':
    case 'Unknown':
    case 'open':
    case 'medium':
      return {
        bg: 'bg-violet-50',
        text: 'text-[#7C3AED]',
        border: 'border-violet-200',
        label: s,
      };
    default:
      return {
        bg: 'bg-slate-100',
        text: 'text-[#475569]',
        border: 'border-slate-200',
        label: s || 'Unavailable',
      };
  }
}

export const DOCUMENT_ROLE_LABELS = {
  tender: 'Tender Document',
  boq: 'Bill of Quantities (BOQ)',
  bid: 'Contractor Bid',
  supporting: 'Supporting Document',
  employer_template: 'Employer BOQ Template (Blank Rates)',
  employer_estimated: 'Employer Estimated BOQ',
  contractor_bid: 'Contractor Priced BOQ',
  comparative_statement: 'Comparative Statement',
  unknown: 'Unclassified Role',
};

export const BOQ_FLAG_DESCRIPTIONS = {
  SPECIFICATION_MISMATCH: 'Contractor specification/grade/dimension differs from the tender specification.',
  QUANTITY_MISMATCH: 'Quoted contractor quantity diverges from tender BOQ quantity.',
  UNIT_MISMATCH: 'Unit of measurement is incompatible or altered compared to the tender item.',
  MODIFIED_DESCRIPTION: 'Item description wording was modified relative to the employer BOQ.',
  DEEMED_INCLUDED: 'Rate left blank in contractor submission; treated per tender deemed-included pricing rule.',
  ARITHMETIC_DISCREPANCY: 'Submitted line amount disagrees with quantity × quoted rate.',
  WORDS_FIGURES_CONFLICT: 'Amount in words conflicts with numeric figure amount.',
};
