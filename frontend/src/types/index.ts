export interface CaseItem {
  id: string;
  case_number: string;
  title: string;
  description: string;
  investigator: string;
  status: 'OPEN' | 'UNDER_REVIEW' | 'CLOSED';
  created_at: string;
  updated_at: string;
  evidence_count: number;
  duplicate_count: number;
  chunk_count: number;
}

export interface EvidenceFile {
  id: string;
  case_id: string;
  original_filename: string;
  file_ext: string;
  mime_type: string;
  file_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  phash: string | null;
  dhash: string | null;
  image_width: number | null;
  image_height: number | null;
  page_or_record_count: number;
  chunk_count: number;
  parse_status: string;
  parse_error: string | null;
  metadata: Record<string, unknown>;
  is_exact_duplicate: boolean;
  duplicate_of_id: string | null;
  uploaded_at: string;
}

export interface EvidenceChunk {
  id: string;
  case_id: string;
  evidence_id: string;
  chunk_index: number;
  source_filename: string;
  reference_type: string;
  reference_label: string;
  page_number: number | null;
  record_index: number | null;
  content: string;
  timestamp_hint: string | null;
  metadata: Record<string, unknown>;
}

export interface IntegrityCheckResult {
  evidence_id: string;
  filename: string;
  expected_sha256: string;
  actual_sha256: string;
  verified: boolean;
  checked_at: string;
  message: string;
}

export interface DuplicatePair {
  id: string;
  case_id: string;
  duplicate_type: 'EXACT_SHA256' | 'NEAR_IMAGE_PHASH';
  similarity_score: number;
  hamming_distance: number | null;
  details: string;
  detected_at: string;
  source_file: EvidenceFile;
  matched_file: EvidenceFile;
}

export interface UploadSummary {
  uploaded: EvidenceFile[];
  duplicates_detected: number;
  errors: Array<{ filename: string; error: string }>;
}

export interface SearchHit {
  chunk_id: string;
  evidence_id: string;
  source_filename: string;
  file_type: string;
  reference_type: string;
  reference_label: string;
  page_number: number | null;
  record_index: number | null;
  content: string;
  timestamp_hint: string | null;
  score: number;
  bm25_score: number;
  semantic_score: number;
  is_exact_duplicate: boolean;
}

export interface SearchResponse {
  query: string;
  retrieval_mode: string;
  total_hits: number;
  hits: SearchHit[];
}

export interface Citation {
  citation_id: string;
  chunk_id: string;
  evidence_id: string;
  source_filename: string;
  file_type: string;
  reference_type: string;
  reference_label: string;
  page_number: number | null;
  record_index: number | null;
  excerpt: string;
  relevance_score: number;
  sha256_prefix: string;
  verified: boolean;
}

export interface AskResponse {
  query_id: string;
  case_id: string;
  question: string;
  answer: string;
  sufficient_evidence: boolean;
  confidence_score: number;
  retrieval_mode: string;
  citations: Citation[];
  contradiction_notes: string[];
  created_at: string;
}

export interface QueryHistoryItem {
  id: string;
  case_id: string;
  question: string;
  answer: string;
  sufficient_evidence: boolean;
  confidence_score: number;
  retrieval_mode: string;
  citations: Citation[];
  created_at: string;
}

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  weight: number;
  degree: number;
  mentions: number;
  evidence_files: string[];
  evidence_id?: string | null;
}

export interface EdgeSourceRef {
  evidence_id: string;
  source_filename: string;
  reference_label: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  weight: number;
  evidence_files: string[];
  evidence_sources?: EdgeSourceRef[];
  relation: string;
}

export type ContradictionReviewStatus = 'POSSIBLE_DISCREPANCY' | 'CONFIRMED_CONTRADICTION' | 'DISMISSED';

export interface ContradictionItem {
  id: string;
  severity: 'HIGH' | 'MEDIUM' | 'LOW';
  category: string;
  entity: string;
  summary: string;
  explanation?: string;
  detection_origin?: string;
  review_status?: ContradictionReviewStatus;
  reviewer_note?: string;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  evidence_a: Record<string, unknown>;
  evidence_b: Record<string, unknown>;
}

export interface CorrelationResponse {
  case_id: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  entity_summary: Record<string, number>;
  contradictions: ContradictionItem[];
  stats: Record<string, unknown>;
}

export interface TimelineEvent {
  id: string;
  case_id?: string;
  case_number?: string;
  timestamp: string;
  normalized_utc?: string;
  original_timestamp?: string;
  original_timezone?: string;
  timezone_assumed?: boolean;
  date_label: string;
  display_time: string;
  precision: string;
  evidence_id: string;
  source_filename: string;
  file_type: string;
  reference_label: string;
  page_number: number | null;
  record_index: number | null;
  summary: string;
  entities: string[];
  category: string;
}

export interface TimelineResponse {
  case_id: string;
  total_events: number;
  available_sources?: string[];
  events: TimelineEvent[];
}

export interface IntegrityStatusItem {
  evidence_id: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  expected_sha256: string;
  last_actual_sha256: string | null;
  status: 'VERIFIED' | 'TAMPERED' | 'MISSING' | 'UNCHECKED';
  exists_on_disk: boolean;
  is_read_only: boolean;
  check_count: number;
  last_checked_at: string | null;
  uploaded_at: string;
}

export interface IntegrityMonitorResponse {
  case_id: string;
  total_files: number;
  verified_count: number;
  tampered_count: number;
  missing_count: number;
  unchecked_count: number;
  total_checks: number;
  items: IntegrityStatusItem[];
}

export interface IntegrityHistoryItem {
  id: string;
  case_id: string;
  evidence_id: string;
  filename: string;
  expected_sha256: string;
  actual_sha256: string;
  verified: boolean;
  checked_at: string;
}

export interface InvestigatorNoteItem {
  id: string;
  case_id: string;
  title: string;
  content: string;
  category: 'FINDING' | 'OBSERVATION' | 'ACTION_ITEM' | 'CHAIN_NOTE';
  author: string;
  created_at: string;
}

export interface CustodyLogItem {
  id: string;
  case_id: string;
  evidence_id: string | null;
  action: string;
  actor: string;
  details: string;
  created_at: string;
}

export interface CaseDashboard {
  case: CaseItem;
  total_files: number;
  total_bytes: number;
  total_chunks: number;
  file_type_breakdown: Record<string, number>;
  exact_duplicate_pairs: number;
  near_duplicate_pairs: number;
  total_queries: number;
  verified_files: number;
  tampered_files?: number;
  entity_count: number;
  contradiction_count: number;
  confirmed_contradiction_count?: number;
  timeline_event_count: number;
  recent_custody_logs: CustodyLogItem[];
}
