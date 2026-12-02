import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { documentsApi, projectsApi } from '../api';

function renderWithRoutes(initialPath, routes) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <WorkspaceProvider>{routes}</WorkspaceProvider>
    </MemoryRouter>
  );
}

describe('BOQ Explorer, Blank-vs-Zero Rates, 25-Contractor Matrix, and Financial Lock', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('displays employer_template notice, Not entered vs ₹0.00, expandable descriptions, and server pagination', async () => {
    const fetchMock = vi.fn().mockImplementation((url) => {
      const s = String(url);
      if (s.endsWith('/api/v2/health')) {
        return Promise.resolve(new Response(JSON.stringify({ status: 'ok', database_connected: true, ocr_available: true, max_contractors_per_project: 25 }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1')) {
        return Promise.resolve(new Response(JSON.stringify({ project_id: 'p1', name: 'Hospital', category: 'Hospitals', procurement_type: 'government', currency: 'INR', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/documents')) {
        return Promise.resolve(new Response(JSON.stringify([{ document_id: 'd_xls', project_id: 'p1', original_filename: 'BOQ.xls', document_type: 'boq', document_role: 'employer_template', media_type: 'application/vnd.ms-excel', size_bytes: 1651712, processing_status: 'completed', content_hash: 'h_xls', created_at: '2026-12-01T00:00:00Z', stage_restricted: false }]), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/contractors')) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/stages')) {
        return Promise.resolve(new Response(JSON.stringify({ financial_stage_unlocked: false, restricted_document_ids: [] }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/history')) {
        return Promise.resolve(new Response(JSON.stringify({ evaluation_runs: [], review_events: [] }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/tender-analysis')) {
        return Promise.resolve(new Response(JSON.stringify({ error: { code: 'NOT_FOUND' } }), { status: 404 }));
      }
      if (s.includes('/workbook')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              detected_format: 'xls_biff80',
              document_role: 'employer_template',
              sheet_names: ['BoQ1', 'Macros'],
              total_rows: 2182,
              work_item_count: 1309,
              section_heading_count: 843,
              ambiguous_row_count: 0,
              hidden_column_count: 47,
              formula_limitation_note: 'xlrd reads cached values only.',
            }),
            { status: 200 }
          )
        );
      }
      if (s.includes('/boq')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              document_id: 'd_xls',
              offset: 0,
              limit: 50,
              total_items: 1309,
              sections: ['1.0 Substructure'],
              items: [
                {
                  boq_item_id: 'b1',
                  item_number: '1.1',
                  description: `${'Concrete M30 grade foundation '.repeat(8)}with full IS 456 curing specification.`,
                  quantity: '25',
                  unit: 'Cum',
                  estimated_rate: null,
                  is_blank_rate: true,
                  is_zero_rate: false,
                  row_classification: 'work_item',
                  source_references: [{ document_id: 'd_xls', filename: 'BOQ.xls', sheet_name: 'BoQ1', row_start: 14 }],
                },
                {
                  boq_item_id: 'b2',
                  item_number: '1.2',
                  description: 'Explicit zero quoted item',
                  quantity: '10',
                  unit: 'Sqm',
                  estimated_rate: '0',
                  is_blank_rate: false,
                  is_zero_rate: true,
                  row_classification: 'work_item',
                  source_references: [{ document_id: 'd_xls', filename: 'BOQ.xls', sheet_name: 'BoQ1', row_start: 15 }],
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    const boqSpy = vi.spyOn(documentsApi, 'boq');
    const { AppRoutes } = await import('../App');
    renderWithRoutes('/projects/p1/boq?docId=d_xls', <AppRoutes />);

    await waitFor(() => expect(boqSpy).toHaveBeenCalled());
    expect(
      await screen.findByText(/Employer-issued BOQ template — contractor rates have not been submitted/i)
    ).toBeInTheDocument();
    expect((await screen.findAllByText('Not entered')).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('₹0.00')).toBeInTheDocument();
    expect(screen.getByText(/BOQ Rows \(1–50 of 1309\)/i)).toBeInTheDocument();

    const expandBtn = screen.getByRole('button', { name: /Expand Full Description/i });
    fireEvent.click(expandBtn);
    expect(screen.getByText(/full IS 456 curing specification/i)).toBeInTheDocument();
  });

  it('never prefetches locked BOQ endpoints and blocks locked financial prices until unlocked', async () => {
    const fetchSpy = vi.fn().mockImplementation((url) => {
      const s = String(url);
      if (s.endsWith('/api/v2/health')) {
        return Promise.resolve(new Response(JSON.stringify({ status: 'ok', database_connected: true, ocr_available: false, max_contractors_per_project: 25 }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects')) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1')) {
        return Promise.resolve(new Response(JSON.stringify({ project_id: 'p1', name: 'P1', category: 'Hospitals', procurement_type: 'government', currency: 'INR', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/documents')) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                document_id: 'd_locked',
                project_id: 'p1',
                original_filename: 'secret_price_bid.xlsx',
                document_type: 'bid',
                media_type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                size_bytes: 1024,
                processing_status: 'pending',
                content_hash: 'h1',
                created_at: '2026-12-01T00:00:00Z',
                stage_restricted: true,
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (s.endsWith('/api/v2/projects/p1/contractors')) {
        return Promise.resolve(new Response(JSON.stringify([{ contractor_id: 'c1', project_id: 'p1', name: 'Alpha', created_at: '2026-12-01T00:00:00Z' }]), { status: 200 }));
      }
      if (s.endsWith('/api/v2/projects/p1/stages')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project_id: 'p1',
              current_stage: 'technical_review',
              financial_stage_unlocked: false,
              restricted_document_ids: ['d_locked'],
              gate_notice: 'Application workflow gate only; does not establish legal tender custody.',
            }),
            { status: 200 }
          )
        );
      }
      if (s.endsWith('/api/v2/projects/p1/history')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ project_id: 'p1', tender_analyses: [], evaluation_runs: [{ analysis_id: 'run1', status: 'completed' }], review_events: [] }),
            { status: 200 }
          )
        );
      }
      if (s.endsWith('/api/v2/projects/p1/tender-analysis')) {
        return Promise.resolve(new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'None' } }), { status: 404 }));
      }
      if (s.endsWith('/api/v2/analyses/run1')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              analysis_id: 'run1',
              project_id: 'p1',
              tender_analysis_id: 'ta1',
              status: 'completed',
              tender_summary: { project_title: 'P1', project_category: 'Hospitals', currency: 'INR', criteria: [], tender_conflicts: [] },
              contractor_evaluations: [
                {
                  contractor_id: 'c1',
                  contractor_profile: { contractor_id: 'c1', contractor_name: 'Alpha' },
                  financial_summary: { contractor_id: 'c1', quoted_amount: '987654321.00', currency: 'INR' },
                  boq_comparison: [],
                },
              ],
              financial_comparison: [{ contractor_id: 'c1', quoted_amount: '987654321.00', currency: 'INR' }],
              comparison_rows: [],
              risk_summary: {},
              warnings: [],
              created_at: '2026-12-01T00:00:00Z',
            }),
            { status: 200 }
          )
        );
      }
      if (s.endsWith('/api/v2/analyses/run1/progress')) {
        return Promise.resolve(new Response(JSON.stringify({ analysis_id: 'run1', project_id: 'p1', status: 'completed', total_contractors: 1, completed_contractors: 1, failed_contractors: 0, updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
      }
      if (s.endsWith('/unlock-financial')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ project_id: 'p1', current_stage: 'financial_unlocked', financial_stage_unlocked: true, restricted_document_ids: ['d_locked'] }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
    });
    vi.stubGlobal('fetch', fetchSpy);

    const { AppRoutes } = await import('../App');
    renderWithRoutes('/projects/p1/financial', <AppRoutes />);

    expect(
      await screen.findByText(/Financial Analysis Locked Until Authorized Stage Transition/i)
    ).toBeInTheDocument();
    // Locked quote value MUST NOT render while locked
    expect(screen.queryByText(/98,76,54,321/)).not.toBeInTheDocument();

    // Also navigate to BOQ Explorer and ensure no fetch hits /documents/d_locked/boq
    fireEvent.click(screen.getByText('BOQ Explorer'));
    expect(await screen.findByText(/Restricted Financial BOQ Locked/i)).toBeInTheDocument();
    const calledUrls = fetchSpy.mock.calls.map(([u]) => String(u));
    expect(calledUrls.some((u) => u.includes('/d_locked/boq'))).toBe(false);
    expect(calledUrls.some((u) => u.includes('/d_locked/workbook'))).toBe(false);

    // Test Stage Authorization requires notes + confirmation
    const unlockSpy = vi.spyOn(projectsApi, 'unlockFinancial');
    fireEvent.click(screen.getByText('Stage Authorization'));
    expect(await screen.findByText(/403 Locked/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.change(screen.getByLabelText(/Authorization Reason/i), {
      target: { value: 'Technical committee approved responsiveness' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Authorize & Unlock Financial Stage/i }));
    await waitFor(() => expect(unlockSpy).toHaveBeenCalledTimes(1));
  });

  it('supports 25 contractors inside BOQ Comparison Matrix with subset selector & flags', async () => {
    const twentyFive = Array.from({ length: 25 }, (_, i) => ({
      contractor_id: `c_${i + 1}`,
      contractor_profile: { contractor_id: `c_${i + 1}`, contractor_name: `Builder ${i + 1}` },
      financial_summary: { contractor_id: `c_${i + 1}`, currency: 'INR' },
      boq_comparison: [
        {
          tender_boq_item_id: 'item_1',
          item_number: '1.1',
          description: 'M30 Concrete 12 mm rebar work',
          tender_quantity: '100',
          tender_unit: 'Cum',
          estimated_rate: '5000',
          contractor_rate: i === 0 ? '4800' : null,
          computed_amount: i === 0 ? '480000' : null,
          matching_method: 'item_number',
          flags: i === 0 ? ['SPECIFICATION_MISMATCH'] : ['DEEMED_INCLUDED'],
          needs_review: true,
          evidence: [],
        },
      ],
    }));

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url) => {
        const s = String(url);
        if (s.endsWith('/api/v2/health')) return Promise.resolve(new Response(JSON.stringify({ status: 'ok', database_connected: true, ocr_available: true, max_contractors_per_project: 25 }), { status: 200 }));
        if (s.endsWith('/api/v2/projects')) return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
        if (s.endsWith('/api/v2/projects/p25')) return Promise.resolve(new Response(JSON.stringify({ project_id: 'p25', name: 'P25', category: 'Hospitals', procurement_type: 'government', currency: 'INR', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
        if (s.endsWith('/documents') || s.endsWith('/contractors')) return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
        if (s.endsWith('/stages')) return Promise.resolve(new Response(JSON.stringify({ financial_stage_unlocked: true, restricted_document_ids: [] }), { status: 200 }));
        if (s.endsWith('/history')) return Promise.resolve(new Response(JSON.stringify({ evaluation_runs: [{ analysis_id: 'r25', status: 'completed' }], review_events: [] }), { status: 200 }));
        if (s.endsWith('/tender-analysis')) return Promise.resolve(new Response(JSON.stringify({ error: { code: 'NOT_FOUND' } }), { status: 404 }));
        if (s.endsWith('/analyses/r25')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                analysis_id: 'r25',
                project_id: 'p25',
                tender_analysis_id: 'ta25',
                status: 'completed',
                tender_summary: { project_title: 'P25', project_category: 'Hospitals', currency: 'INR', criteria: [] },
                contractor_evaluations: twentyFive,
                financial_comparison: [],
                comparison_rows: [],
                risk_summary: {},
                created_at: '2026-12-01T00:00:00Z',
              }),
              { status: 200 }
            )
          );
        }
        if (s.endsWith('/analyses/r25/progress')) return Promise.resolve(new Response(JSON.stringify({ analysis_id: 'r25', project_id: 'p25', status: 'completed', total_contractors: 25, completed_contractors: 25, failed_contractors: 0, updated_at: '2026-12-01T00:00:00Z' }), { status: 200 }));
        return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
      })
    );

    const { AppRoutes } = await import('../App');
    renderWithRoutes('/projects/p25/boq-comparison', <AppRoutes />);

    expect(await screen.findByText(/Visible Contractors \(6 of 25\)/i)).toBeInTheDocument();
    expect(screen.getByText('SPECIFICATION_MISMATCH')).toBeInTheDocument();
    expect(screen.getAllByText('DEEMED_INCLUDED').length).toBeGreaterThan(0);
  });
});
