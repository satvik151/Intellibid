import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ConditionTree } from '../components/evaluation/ConditionTree';
import { FormulaPanel } from '../components/evaluation/FormulaPanel';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { SystemStatusPage } from '../pages/System/SystemStatusPage';
import { evaluationApi } from '../api';

describe('ConditionTree, FormulaPanel, EvidenceDrawer, Review Overrides, and Resilience', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders nested AND/OR ConditionTree preserving Pass/Fail/Unknown without coercion', () => {
    const tree = {
      op: 'AND',
      description: 'Similar Project Qualification',
      children: [
        { op: 'equal', field: 'project_category', expected_value: 'Hospitals' },
        { op: 'minimum', field: 'project_value', expected_value: '250000000', expected_unit: 'INR' },
        { op: 'document_presence', field: 'completion_certificate', expected_value: 'Required' },
      ],
    };
    const leafResults = {
      project_category: { status: 'Supported', observed_value: 'Hospitals', reason: 'Exact match' },
      project_value: { status: 'Not Supported', observed_value: '180000000', reason: 'Below 25 Cr' },
      completion_certificate: { status: 'Unknown', observed_value: null, reason: 'Missing certificate' },
    };

    render(
      <ConditionTree
        node={tree}
        compositeStatus="Not Supported"
        leafResults={leafResults}
      />
    );

    expect(screen.getByText('AND')).toBeInTheDocument();
    expect(screen.getByText('Pass')).toBeInTheDocument();
    expect(screen.getByText('Fail')).toBeInTheDocument();
    expect(screen.getByText('Unknown')).toBeInTheDocument();
  });

  it('renders FormulaPanel Unresolved state and submits inputs safely to backend AST endpoint', async () => {
    const evalSpy = vi.spyOn(evaluationApi, 'evaluateFormula').mockResolvedValue({
      formula_id: 'fmt_1',
      name: 'Available Bid Capacity',
      expression: 'A * N * 2 - B',
      inputs_used: { A: '500', N: '3', B: '200' },
      computed_value: '2800',
      threshold_value: '2000',
      status: 'Supported',
      missing_inputs: [],
    });

    render(
      <FormulaPanel
        analysisId="run_1"
        contractorId="c_1"
        formulas={[
          {
            formula_id: 'fmt_1',
            name: 'Available Bid Capacity',
            expression: 'A * N * 2 - B',
            variables: { A: 'Max turnover', N: 'Years', B: 'Commitments' },
            unit: 'INR',
          },
        ]}
        formulaResults={[
          {
            formula_id: 'fmt_1',
            name: 'Available Bid Capacity',
            expression: 'A * N * 2 - B',
            inputs_used: { A: null, N: null, B: null },
            computed_value: null,
            threshold_value: '2000',
            status: 'Unknown',
            missing_inputs: ['A', 'B', 'N'],
          },
        ]}
      />
    );

    expect(screen.getAllByText('Unresolved').length).toBeGreaterThan(0);
    expect(screen.getByText('A, B, N')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Enter \/ Verify Variable Inputs/i }));
    fireEvent.click(screen.getByRole('button', { name: /Compute via Backend AST/i }));
    await waitFor(() => expect(evalSpy).toHaveBeenCalledTimes(1));
  });

  it('displays Uncalibrated confidence, Evidence coordinates, and persists human review override', async () => {
    const reviewSpy = vi.spyOn(evaluationApi, 'reviewFinding').mockResolvedValue({
      finding_id: 'f_m25',
      status: 'Requires Review',
      requires_human_review: true,
      reviewer_notes: 'Confirmed slab sample report needed',
      reviewed_at: '2026-12-02T05:00:00Z',
    });

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url) => {
        const s = String(url);
        if (s.endsWith('/api/v2/health')) return Promise.resolve(new Response(JSON.stringify({ status: 'ok', database_connected: true, ocr_available: true, max_contractors_per_project: 25 }), { status: 200 }));
        if (s.endsWith('/api/v2/projects')) return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
        if (s.endsWith('/api/v2/projects/p1')) return Promise.resolve(new Response(JSON.stringify({ project_id: 'p1', name: 'Hosp', category: 'Hospitals', procurement_type: 'government', currency: 'INR', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
        if (s.endsWith('/documents') || s.endsWith('/contractors')) return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
        if (s.endsWith('/stages')) return Promise.resolve(new Response(JSON.stringify({ financial_stage_unlocked: true, restricted_document_ids: [] }), { status: 200 }));
        if (s.endsWith('/history')) return Promise.resolve(new Response(JSON.stringify({ evaluation_runs: [{ analysis_id: 'run_1', status: 'completed' }], review_events: [] }), { status: 200 }));
        if (s.endsWith('/tender-analysis')) return Promise.resolve(new Response(JSON.stringify({ error: { code: 'NOT_FOUND' } }), { status: 404 }));
        if (s.endsWith('/analyses/run_1')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                analysis_id: 'run_1',
                project_id: 'p1',
                tender_analysis_id: 'ta1',
                status: 'completed',
                tender_summary: {
                  project_title: 'Hosp',
                  project_category: 'Hospitals',
                  currency: 'INR',
                  criteria: [{ criterion_id: 'c_conc', title: 'Concrete Grade', comparison_operator: 'minimum' }],
                },
                contractor_evaluations: [
                  {
                    contractor_id: 'ctr1',
                    contractor_profile: { contractor_id: 'ctr1', contractor_name: 'Synth Civil' },
                    financial_summary: { contractor_id: 'ctr1', currency: 'INR' },
                    criterion_findings: [
                      {
                        finding_id: 'f_m25',
                        criterion_id: 'c_conc',
                        contractor_id: 'ctr1',
                        category: 'technical',
                        status: 'Deviation',
                        expected_value: 'M30',
                        observed_value: 'M25',
                        reason: 'Offered M25 is below required M30',
                        rule_flags: ['UNCALIBRATED_CONFIDENCE', 'DETERMINISTIC_RULE_AGREEMENT'],
                        requires_human_review: true,
                        confidence: null,
                        evidence: [
                          {
                            document_id: 'd1',
                            filename: 'bid.pdf',
                            page_no: 4,
                            source_text: 'Proposed RCC M25 instead of M30.',
                          },
                        ],
                      },
                    ],
                    scope_findings: [],
                  },
                ],
                financial_comparison: [],
                comparison_rows: [],
                risk_summary: {},
                created_at: '2026-12-01T00:00:00Z',
              }),
              { status: 200 }
            )
          );
        }
        if (s.endsWith('/analyses/run_1/progress')) return Promise.resolve(new Response(JSON.stringify({ analysis_id: 'run_1', project_id: 'p1', status: 'completed', total_contractors: 1, completed_contractors: 1, failed_contractors: 0, updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
        return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
      })
    );

    const { AppRoutes } = await import('../App');
    render(
      <MemoryRouter initialEntries={['/projects/p1/technical']}>
        <WorkspaceProvider>
          <AppRoutes />
        </WorkspaceProvider>
      </MemoryRouter>
    );

    expect((await screen.findAllByText('Uncalibrated')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Deviation').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole('button', { name: /Evidence & Review/i }));
    expect(await screen.findByText(/PDF Page: 4/i)).toBeInTheDocument();
    expect(screen.getByText(/Proposed RCC M25 instead of M30/i)).toBeInTheDocument();

    fireEvent.change(screen.getByDisplayValue('Deviation'), {
      target: { value: 'Requires Review' },
    });
    // Try saving without reason -> validation message
    fireEvent.click(screen.getByRole('button', { name: /Save Human Review Decision/i }));
    expect(await screen.findByText(/clear reviewer reason is required/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/Required for status overrides/i), {
      target: { value: 'Confirmed slab sample report needed' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Human Review Decision/i }));
    await waitFor(() => expect(reviewSpy).toHaveBeenCalledTimes(1));
  });

  it('displays System Status accurately when Ollama is offline and treats missing fields as Unknown', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url) => {
        if (String(url).endsWith('/api/v2/health')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                status: 'ok',
                database_connected: true,
                ocr_available: false,
                ollama_available: false,
                max_contractors_per_project: 25,
                allowed_extensions: ['.pdf', '.xls', '.xlsx', '.csv'],
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      })
    );

    render(
      <MemoryRouter initialEntries={['/system']}>
        <WorkspaceProvider>
          <Routes>
            <Route path="/system" element={<SystemStatusPage />} />
          </Routes>
        </WorkspaceProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Connected')).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
    expect(screen.getByText('.pdf, .xls, .xlsx, .csv')).toBeInTheDocument();
    // llm_model & embedding_backend absent -> displays Unknown cleanly
    expect(screen.getAllByText('Unknown').length).toBeGreaterThanOrEqual(2);
  });
});
