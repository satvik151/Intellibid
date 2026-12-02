import { describe, expect, it } from 'vitest';
import {
  formatCompactCrore,
  formatMoney,
  formatPercent,
  getStatusTone,
} from '../utils/formatters';

describe('Financial & status formatters', () => {
  it('preserves high-precision Decimal Indian Rupee formatting without JS float rounding', () => {
    expect(formatMoney('8517429356.00', 'INR')).toBe('₹8,51,74,29,356.00');
    expect(formatMoney('12776144034.50', 'INR')).toBe('₹12,77,61,44,034.50');
    expect(formatMoney('99999999999999.99', 'INR')).toBe('₹9,99,99,99,99,99,999.99');
  });

  it('distinguishes explicit zero from null or blank values', () => {
    expect(formatMoney('0', 'INR')).toBe('₹0.00');
    expect(formatMoney(0, 'INR')).toBe('₹0.00');
    expect(formatMoney(null, 'INR')).toBe('Unavailable');
    expect(formatMoney(undefined, 'INR', { emptyLabel: 'Not entered' })).toBe('Not entered');
  });

  it('formats compact crore strings and preserves missing percentages as Unavailable', () => {
    expect(formatCompactCrore('8517429356.00')).toBe('₹851.74 Cr');
    expect(formatPercent(null)).toBe('Unavailable');
    expect(formatPercent('-4.25')).toBe('-4.25%');
  });

  it('maps frozen scope statuses and V2 evaluation statuses cleanly', () => {
    expect(getStatusTone('Excluded').label).toBe('Excluded');
    expect(getStatusTone('Partial').label).toBe('Partial');
    expect(getStatusTone('Unclear').label).toBe('Unclear');
    expect(getStatusTone('Included').label).toBe('Included');
    expect(getStatusTone('Not Found').label).toBe('Not Found');
    expect(getStatusTone('Unknown').label).toBe('Unknown');
  });
});
