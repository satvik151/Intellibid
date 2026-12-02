export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') || 'http://127.0.0.1:8000';

export class ApiError extends Error {
  constructor({ status = 0, code = 'NETWORK_ERROR', message = 'Request failed.', detail = null }) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
  }

  get isFinancialLocked() {
    return this.status === 403 && this.code === 'FINANCIAL_STAGE_LOCKED';
  }
}

function buildUrl(path, params) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = new URL(`${API_BASE_URL}${normalizedPath}`);
  if (params) {
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '') {
        url.searchParams.set(key, String(val));
      }
    });
  }
  return url.toString();
}

async function parseErrorResponse(response) {
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  const errObj = payload?.error;
  if (errObj && (errObj.code || errObj.message)) {
    return new ApiError({
      status: response.status,
      code: errObj.code || `HTTP_${response.status}`,
      message: errObj.message || `Request failed with HTTP ${response.status}.`,
      detail: payload,
    });
  }
  const fastApiDetail =
    typeof payload?.detail === 'string'
      ? payload.detail
      : Array.isArray(payload?.detail)
        ? payload.detail.map((d) => d?.msg || JSON.stringify(d)).join('; ')
        : null;
  return new ApiError({
    status: response.status,
    code: `HTTP_${response.status}`,
    message: fastApiDetail || response.statusText || `HTTP error ${response.status}`,
    detail: payload,
  });
}

async function executeFetch(url, options = {}, { timeoutMs = 60000 } = {}) {
  const controller = new AbortController();
  const externalSignal = options.signal;
  let onExternalAbort = null;
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort(externalSignal.reason);
    } else {
      onExternalAbort = () => controller.abort(externalSignal.reason);
      externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }
  const timer = setTimeout(() => controller.abort(new Error('Request timeout')), timeoutMs);

  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
    });
    if (!response.ok) {
      throw await parseErrorResponse(response);
    }
    return response;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err?.name === 'AbortError') {
      throw new ApiError({
        status: 0,
        code: 'REQUEST_ABORTED',
        message: 'Request was cancelled or timed out before completing.',
      });
    }
    throw new ApiError({
      status: 0,
      code: 'BACKEND_UNAVAILABLE',
      message:
        'Unable to reach the IntelliBid backend server. Verify the API server is running on ' +
        API_BASE_URL,
    });
  } finally {
    clearTimeout(timer);
    if (externalSignal && onExternalAbort) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export async function requestJson(
  path,
  { method = 'GET', body, params, signal, timeoutMs = 60000 } = {}
) {
  const url = buildUrl(path, params);
  const headers = {};
  const fetchOptions = { method, headers, signal };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    fetchOptions.body = JSON.stringify(body);
  }
  const response = await executeFetch(url, fetchOptions, { timeoutMs });
  if (response.status === 204) return null;
  return response.json();
}

export async function uploadMultipart(path, formData, { signal, timeoutMs = 300000 } = {}) {
  const url = buildUrl(path);
  const response = await executeFetch(
    url,
    {
      method: 'POST',
      body: formData,
      signal,
    },
    { timeoutMs }
  );
  return response.json();
}

export async function fetchAuthorizedBlob(path, { signal, timeoutMs = 120000 } = {}) {
  const url = buildUrl(path);
  const response = await executeFetch(url, { method: 'GET', signal }, { timeoutMs });
  const blob = await response.blob();
  const disposition = response.headers.get('content-disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  return {
    blob,
    filename: match ? match[1] : null,
    contentType: response.headers.get('content-type') || blob.type || 'application/octet-stream',
  };
}
