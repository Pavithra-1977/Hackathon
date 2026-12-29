import type {
  AskResponse,
  CaseDashboard,
  CaseItem,
  ContradictionReviewStatus,
  CorrelationResponse,
  CustodyLogItem,
  DuplicatePair,
  EvidenceChunk,
  EvidenceFile,
  IntegrityCheckResult,
  IntegrityHistoryItem,
  IntegrityMonitorResponse,
  InvestigatorNoteItem,
  QueryHistoryItem,
  SearchResponse,
  TimelineResponse,
  UploadSummary,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === 'string') {
        detail = body.detail;
      }
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; service: string; storage?: string }>('/health'),

  listCases: () => request<CaseItem[]>('/cases'),
  createCase: (payload: {
    title: string;
    case_number?: string;
    description?: string;
    investigator?: string;
  }) =>
    request<CaseItem>('/cases', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateCase: (
    caseId: string,
    payload: Partial<Pick<CaseItem, 'title' | 'description' | 'investigator' | 'status'>>,
  ) =>
    request<CaseItem>(`/cases/${caseId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getCustodyLogs: (caseId: string) => request<CustodyLogItem[]>(`/cases/${caseId}/custody`),

  listEvidence: (caseId: string, fileType?: string) => {
    const qs = fileType && fileType !== 'all' ? `?file_type=${encodeURIComponent(fileType)}` : '';
    return request<EvidenceFile[]>(`/cases/${caseId}/evidence${qs}`);
  },
  uploadEvidence: (caseId: string, files: File[]) => {
    const formData = new FormData();
    files.forEach((f) => formData.append('files', f));
    return request<UploadSummary>(`/cases/${caseId}/evidence/upload`, {
      method: 'POST',
      body: formData,
    });
  },
  getEvidenceChunks: (caseId: string, evidenceId: string) =>
    request<EvidenceChunk[]>(`/cases/${caseId}/evidence/${evidenceId}/chunks`),
  verifyEvidence: (caseId: string, evidenceId: string) =>
    request<IntegrityCheckResult>(`/cases/${caseId}/evidence/${evidenceId}/verify`, {
      method: 'POST',
    }),
  getDownloadUrl: (caseId: string, evidenceId: string) =>
    `${API_BASE}/cases/${caseId}/evidence/${evidenceId}/download`,
  getPreviewUrl: (caseId: string, evidenceId: string) =>
    `${API_BASE}/cases/${caseId}/evidence/${evidenceId}/preview`,

  listDuplicates: (caseId: string) => request<DuplicatePair[]>(`/cases/${caseId}/duplicates`),
  rescanDuplicates: (caseId: string, threshold: number) =>
    request<{ exact_pairs: number; near_pairs: number; total: number }>(
      `/cases/${caseId}/duplicates/rescan?phash_threshold=${threshold}`,
      { method: 'POST' },
    ),

  searchEvidence: (
    caseId: string,
    payload: { query: string; top_k?: number; file_types?: string[]; include_duplicates?: boolean },
  ) =>
    request<SearchResponse>(`/cases/${caseId}/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  askQuestion: (
    caseId: string,
    payload: { question: string; top_k?: number; include_duplicates?: boolean },
  ) =>
    request<AskResponse>(`/cases/${caseId}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getQueryHistory: (caseId: string) => request<QueryHistoryItem[]>(`/cases/${caseId}/queries`),

  getDashboard: (caseId: string) => request<CaseDashboard>(`/cases/${caseId}/dashboard`),
  getCorrelation: (caseId: string) => request<CorrelationResponse>(`/cases/${caseId}/correlation`),
  reviewContradiction: (
    caseId: string,
    contradictionId: string,
    payload: { review_status: ContradictionReviewStatus; reviewer_note?: string; reviewed_by?: string },
  ) =>
    request<{ contradiction_id: string; review_status: string; reviewed_at: string }>(
      `/cases/${caseId}/contradictions/${encodeURIComponent(contradictionId)}/review`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),

  getTimeline: (
    caseId: string | 'ALL',
    params?: {
      source_filename?: string;
      category?: string;
      start_time?: string;
      end_time?: string;
      include_date_only?: boolean;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params?.source_filename) qs.set('source_filename', params.source_filename);
    if (params?.category && params.category !== 'ALL') qs.set('category', params.category);
    if (params?.start_time) qs.set('start_time', params.start_time);
    if (params?.end_time) qs.set('end_time', params.end_time);
    if (params?.include_date_only === false) qs.set('include_date_only', 'false');
    const qstr = qs.toString();
    if (caseId === 'ALL') return request<TimelineResponse>(`/timeline${qstr ? `?${qstr}` : ''}`);
    return request<TimelineResponse>(`/cases/${caseId}/timeline${qstr ? `?${qstr}` : ''}`);
  },

  getIntegrityMonitor: (caseId: string) => request<IntegrityMonitorResponse>(`/cases/${caseId}/integrity`),
  verifyAllIntegrity: (caseId: string) =>
    request<IntegrityMonitorResponse>(`/cases/${caseId}/integrity/verify-all`, { method: 'POST' }),
  getIntegrityHistory: (caseId: string, params?: { evidence_id?: string; failed_only?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.evidence_id) qs.set('evidence_id', params.evidence_id);
    if (params?.failed_only) qs.set('failed_only', 'true');
    const qstr = qs.toString();
    return request<IntegrityHistoryItem[]>(`/cases/${caseId}/integrity/history${qstr ? `?${qstr}` : ''}`);
  },

  listNotes: (caseId: string) => request<InvestigatorNoteItem[]>(`/cases/${caseId}/notes`),
  createNote: (
    caseId: string,
    payload: {
      title: string;
      content: string;
      category: InvestigatorNoteItem['category'];
      author?: string;
    },
  ) =>
    request<InvestigatorNoteItem>(`/cases/${caseId}/notes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteNote: (caseId: string, noteId: string) =>
    request<{ deleted: string }>(`/cases/${caseId}/notes/${noteId}`, { method: 'DELETE' }),

  getReportPdfUrl: (caseId: string) => `${API_BASE}/cases/${caseId}/report/pdf`,
};

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1);
  return `${(bytes / Math.pow(k, i)).toFixed(i === 0 ? 0 : 1)} ${sizes[i]}`;
}

export function formatDateTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}
