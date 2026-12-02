import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, requestJson, uploadMultipart } from '../api/client';
import { documentsApi } from '../api';

describe('Centralized API client', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('returns parsed JSON on success and preserves Decimal strings', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ estimated_budget: '8517429356.00' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      )
    );
    const data = await requestJson('/api/v2/projects/p1');
    expect(data.estimated_budget).toBe('8517429356.00');
  });

  it('normalizes 403 FINANCIAL_STAGE_LOCKED from backend ErrorResponse', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: 'FINANCIAL_STAGE_LOCKED',
              message: 'Financial submission is locked pending technical completion.',
            },
          }),
          { status: 403, headers: { 'Content-Type': 'application/json' } }
        )
      )
    );

    await expect(documentsApi.boq('doc_1', { offset: 0, limit: 50 })).rejects.toMatchObject({
      status: 403,
      code: 'FINANCIAL_STAGE_LOCKED',
      isFinancialLocked: true,
    });
  });

  it('normalizes 422 validation error and network unavailable error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ detail: [{ msg: 'Field required' }] }),
          { status: 422, headers: { 'Content-Type': 'application/json' } }
        )
      )
    );
    await expect(requestJson('/api/v2/projects', { method: 'POST', body: {} })).rejects.toThrow(
      ApiError
    );

    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(requestJson('/api/v2/health')).rejects.toMatchObject({
      code: 'BACKEND_UNAVAILABLE',
    });
  });

  it('passes multipart FormData without forcing Content-Type header and encodes query params', async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ items: [], total_items: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      )
    );
    vi.stubGlobal('fetch', fetchMock);

    const fd = new FormData();
    fd.append('document_type', 'boq');
    await uploadMultipart('/api/v2/projects/p1/documents', fd);
    const [, uploadOpts] = fetchMock.mock.calls[0];
    expect(uploadOpts.body).toBe(fd);

    await documentsApi.boq('doc_1', { offset: 50, limit: 50, search: 'M30' });
    const [boqUrl] = fetchMock.mock.calls[1];
    expect(boqUrl).toContain('offset=50');
    expect(boqUrl).toContain('limit=50');
    expect(boqUrl).toContain('search=M30');
  });
});
