import { fetchAuthorizedBlob, requestJson, uploadMultipart } from './client';

export const systemApi = {
  health(signal) {
    return requestJson('/api/v2/health', { signal, timeoutMs: 8000 });
  },
};

export const projectsApi = {
  list(signal) {
    return requestJson('/api/v2/projects', { signal });
  },
  get(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}`, { signal });
  },
  create(payload, signal) {
    return requestJson('/api/v2/projects', { method: 'POST', body: payload, signal });
  },
  update(projectId, payload, signal) {
    return requestJson(`/api/v2/projects/${projectId}`, { method: 'PATCH', body: payload, signal });
  },
  history(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/history`, { signal });
  },
  stages(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/stages`, { signal });
  },
  unlockFinancial(projectId, payload, signal) {
    return requestJson(`/api/v2/projects/${projectId}/stages/unlock-financial`, {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: 180000,
    });
  },
  importRealWorldSample(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/import-real-world-sample`, {
      method: 'POST',
      signal,
      timeoutMs: 300000,
    });
  },
};

export const contractorsApi = {
  list(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/contractors`, { signal });
  },
  create(projectId, payload, signal) {
    return requestJson(`/api/v2/projects/${projectId}/contractors`, {
      method: 'POST',
      body: payload,
      signal,
    });
  },
};

export const documentsApi = {
  list(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/documents`, { signal });
  },
  get(documentId, signal) {
    return requestJson(`/api/v2/documents/${documentId}`, { signal });
  },
  upload(projectId, { file, documentType, contractorId, stageRestricted }, signal) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('document_type', documentType);
    if (contractorId) {
      formData.append('contractor_id', contractorId);
    }
    if (stageRestricted) {
      formData.append('stage_restricted', 'true');
    }
    return uploadMultipart(`/api/v2/projects/${projectId}/documents`, formData, { signal });
  },
  process(documentId, signal) {
    return requestJson(`/api/v2/documents/${documentId}/process`, {
      method: 'POST',
      signal,
      timeoutMs: 300000,
    });
  },
  parsed(documentId, signal) {
    return requestJson(`/api/v2/documents/${documentId}/parsed`, { signal });
  },
  workbook(documentId, signal) {
    return requestJson(`/api/v2/documents/${documentId}/workbook`, { signal });
  },
  boq(documentId, params, signal) {
    return requestJson(`/api/v2/documents/${documentId}/boq`, { params, signal });
  },
  downloadContent(documentId, signal) {
    return fetchAuthorizedBlob(`/api/v2/documents/${documentId}/content`, { signal });
  },
};

export const tenderApi = {
  analyze(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/tender-analysis`, {
      method: 'POST',
      signal,
      timeoutMs: 360000,
    });
  },
  getLatest(projectId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/tender-analysis`, { signal });
  },
  getById(analysisId, signal) {
    return requestJson(`/api/v2/tender-analyses/${analysisId}`, { signal });
  },
  patchCriterion(analysisId, criterionId, payload, signal) {
    return requestJson(`/api/v2/tender-analyses/${analysisId}/criteria/${criterionId}`, {
      method: 'PATCH',
      body: payload,
      signal,
    });
  },
  addManualCriterion(analysisId, payload, signal) {
    return requestJson(`/api/v2/tender-analyses/${analysisId}/criteria`, {
      method: 'POST',
      body: payload,
      signal,
    });
  },
  approve(analysisId, signal) {
    return requestJson(`/api/v2/tender-analyses/${analysisId}/approve`, {
      method: 'POST',
      signal,
    });
  },
  reviewConflict(analysisId, conflictId, payload, signal) {
    return requestJson(`/api/v2/tender-analyses/${analysisId}/conflicts/${conflictId}`, {
      method: 'PATCH',
      body: payload,
      signal,
    });
  },
};

export const evaluationApi = {
  start(projectId, tenderAnalysisId, signal) {
    return requestJson(`/api/v2/projects/${projectId}/evaluate`, {
      method: 'POST',
      body: tenderAnalysisId ? { tender_analysis_id: tenderAnalysisId } : {},
      signal,
    });
  },
  progress(analysisId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}/progress`, { signal });
  },
  get(analysisId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}`, { signal });
  },
  comparison(analysisId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}/comparison`, { signal });
  },
  contractor(analysisId, contractorId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}/contractors/${contractorId}`, { signal });
  },
  risks(analysisId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}/risks`, { signal });
  },
  retryContractor(analysisId, contractorId, signal) {
    return requestJson(`/api/v2/analyses/${analysisId}/retry/${contractorId}`, {
      method: 'POST',
      signal,
      timeoutMs: 360000,
    });
  },
  reviewFinding(findingId, payload, signal) {
    return requestJson(`/api/v2/findings/${findingId}/review`, {
      method: 'POST',
      body: payload,
      signal,
    });
  },
  evaluateFormula(analysisId, contractorId, formulaId, payload, signal) {
    return requestJson(
      `/api/v2/analyses/${analysisId}/contractors/${contractorId}/formulas/${formulaId}/evaluate`,
      {
        method: 'POST',
        body: payload,
        signal,
      }
    );
  },
};
