import React, { useEffect, useState } from 'react';
import {
  Sparkles,
  Search,
  ShieldCheck,
  AlertTriangle,
  History,
  Send,
  FileText,
  Info,
  Eye,
  X,
} from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import type { AskResponse, Citation, EvidenceChunk, QueryHistoryItem, SearchHit } from '../types';
import { FileTypeBadge } from '../components/Badge';

interface Props {
  caseId: string;
}

const SUGGESTED_QUESTIONS = [
  'What IP address received the suspicious data upload?',
  'Who connected a USB device and when did it happen?',
  'Are there discrepancies regarding Marcus Vance on 2026-11-14?',
  'Which cloud storage domain was used for exfiltration?',
  'Did anyone access the server room after midnight?',
];

export function ForensicQueryPage({ caseId }: Props) {
  const [mode, setMode] = useState<'ask' | 'search'>('ask');
  const [question, setQuestion] = useState('');
  const [includeDuplicates, setIncludeDuplicates] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [history, setHistory] = useState<QueryHistoryItem[]>([]);

  const [searchHits, setSearchHits] = useState<SearchHit[]>([]);
  const [searchMode, setSearchMode] = useState<string>('');
  const [searchTypes, setSearchTypes] = useState<string[]>([]);

  const [inspectCit, setInspectCit] = useState<Citation | null>(null);
  const [inspectChunks, setInspectChunks] = useState<EvidenceChunk[]>([]);
  const [inspectLoading, setInspectLoading] = useState(false);

  const handleInspectCitation = async (cit: Citation) => {
    setInspectCit(cit);
    setInspectChunks([]);
    setInspectLoading(true);
    try {
      const data = await api.getEvidenceChunks(caseId, cit.evidence_id);
      setInspectChunks(data);
    } catch {
      setInspectChunks([]);
    } finally {
      setInspectLoading(false);
    }
  };

  const loadHistory = async () => {
    try {
      const data = await api.getQueryHistory(caseId);
      setHistory(data);
    } catch {
      // ignore initial history errors
    }
  };

  useEffect(() => {
    loadHistory();
  }, [caseId]);

  const handleAsk = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (q.length < 3) return;
    if (qOverride) setQuestion(qOverride);
    setLoading(true);
    setError(null);
    try {
      const res = await api.askQuestion(caseId, {
        question: q,
        top_k: 6,
        include_duplicates: includeDuplicates,
      });
      setAnswer(res);
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Query failed');
    } finally {
      setLoading(false);
    }
  };

  const handleSearch = async () => {
    const q = question.trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.searchEvidence(caseId, {
        query: q,
        top_k: 12,
        file_types: searchTypes.length > 0 ? searchTypes : undefined,
        include_duplicates: includeDuplicates,
      });
      setSearchHits(res.hits);
      setSearchMode(res.retrieval_mode);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed');
    } finally {
      setLoading(false);
    }
  };

  const toggleType = (ft: string) => {
    setSearchTypes((prev) => (prev.includes(ft) ? prev.filter((t) => t !== ft) : [...prev, ft]));
  };

  const renderModeBadge = (m: string) => {
    if (m.includes('st_faiss')) return 'Sentence-Transformers + FAISS + BM25';
    if (m.includes('bm25_tfidf')) return 'Hybrid BM25 + TF-IDF Cosine';
    return m || 'Not Run';
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Main Query Box */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h2 className="card-title">
              <Sparkles size={17} /> ForensicQuery — AI Investigation Assistant (FOR06)
            </h2>
            <p className="card-subtitle">
              Ask questions across all uploaded evidence. Every answer is strictly grounded with DB-verified citations or refused if evidence is insufficient.
            </p>
          </div>
          <div className="tabs">
            <button className={`tab-btn ${mode === 'ask' ? 'active' : ''}`} onClick={() => setMode('ask')}>
              <Sparkles size={12} style={{ marginRight: 5, verticalAlign: '-1px' }} />
              AI Q&amp;A
            </button>
            <button className={`tab-btn ${mode === 'search' ? 'active' : ''}`} onClick={() => setMode('search')}>
              <Search size={12} style={{ marginRight: 5, verticalAlign: '-1px' }} />
              Hybrid Search
            </button>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (mode === 'ask') handleAsk();
            else handleSearch();
          }}
        >
          <div style={{ display: 'flex', gap: 10 }}>
            <input
              className="input"
              style={{ fontSize: 14, padding: '11px 14px' }}
              placeholder={
                mode === 'ask'
                  ? 'Ask an investigative question across uploaded PDFs, CSVs, JSON logs, DOCX, TXT, and image EXIF...'
                  : 'Search exact IPs, emails, usernames, timestamps, keywords, or forensic phrases...'
              }
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" style={{ padding: '0 20px' }} disabled={loading}>
              {mode === 'ask' ? <Send size={15} /> : <Search size={15} />}
              {loading ? 'Analyzing...' : mode === 'ask' ? 'Ask FORENSIQ' : 'Search'}
            </button>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, flexWrap: 'wrap', gap: 10 }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-secondary)', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={includeDuplicates}
                onChange={(e) => setIncludeDuplicates(e.target.checked)}
              />
              Include exact SHA-256 duplicate copies in retrieval
            </label>
            {mode === 'search' && (
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                {['pdf', 'text', 'csv', 'json', 'docx', 'image'].map((ft) => (
                  <button
                    key={ft}
                    type="button"
                    className={`btn btn-sm ${searchTypes.includes(ft) ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => toggleType(ft)}
                    style={{ fontSize: 11, padding: '3px 8px' }}
                  >
                    {ft.toUpperCase()}
                  </button>
                ))}
              </div>
            )}
          </div>
        </form>

        {mode === 'ask' && (
          <div style={{ marginTop: 14, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
            <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--text-muted)' }}>Suggested:</span>
            {SUGGESTED_QUESTIONS.map((sq) => (
              <button
                key={sq}
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ fontSize: 11.5, fontWeight: 500, borderRadius: 999 }}
                onClick={() => handleAsk(sq)}
                disabled={loading}
              >
                {sq}
              </button>
            ))}
          </div>
        )}

        {error && <div className="alert alert-danger" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      {/* Results Area */}
      {mode === 'ask' ? (
        <div className="grid-3" style={{ gridTemplateColumns: 'minmax(0, 2fr) minmax(260px, 1fr)', alignItems: 'start' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {answer ? (
              <div className="card">
                <div className="card-header" style={{ flexWrap: 'wrap' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    {answer.sufficient_evidence ? (
                      <span className="badge badge-success">
                        <ShieldCheck size={12} /> GROUNDED &amp; CITED
                      </span>
                    ) : (
                      <span className="badge badge-warning">
                        <AlertTriangle size={12} /> INSUFFICIENT EVIDENCE
                      </span>
                    )}
                    <span className="badge badge-navy">
                      Confidence: {Math.round(answer.confidence_score * 100)}%
                    </span>
                    <span className="badge badge-neutral" title="Active retrieval backend">
                      {renderModeBadge(answer.retrieval_mode)}
                    </span>
                  </div>
                  <span style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                    {formatDateTime(answer.created_at)}
                  </span>
                </div>

                <div style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 8 }}>
                  <strong>Question:</strong> {answer.question}
                </div>

                <div
                  className={answer.sufficient_evidence ? '' : 'alert alert-warning'}
                  style={
                    answer.sufficient_evidence
                      ? {
                          background: 'var(--navy-50)',
                          border: '1px solid #d5e1f7',
                          borderRadius: 10,
                          padding: 16,
                          fontSize: 13.8,
                          lineHeight: 1.65,
                          whiteSpace: 'pre-wrap',
                          color: 'var(--text-primary)',
                        }
                      : { fontSize: 13.5, lineHeight: 1.6 }
                  }
                >
                  {answer.answer.split('**').map((seg, i) =>
                    i % 2 === 1 ? <strong key={i}>{seg}</strong> : <React.Fragment key={i}>{seg}</React.Fragment>,
                  )}
                </div>

                {answer.contradiction_notes.length > 0 && (
                  <div className="alert alert-danger" style={{ marginTop: 14, flexDirection: 'column', gap: 4 }}>
                    <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 6 }}>
                      <AlertTriangle size={14} /> Cross-Evidence Contradiction Alerts
                    </div>
                    {answer.contradiction_notes.map((n, i) => (
                      <div key={i} style={{ fontSize: 12.5 }}>
                        • {n}
                      </div>
                    ))}
                  </div>
                )}

                {answer.citations.length > 0 && (
                  <div style={{ marginTop: 18 }}>
                    <h4 style={{ margin: '0 0 10px', fontSize: 13.5, color: 'var(--navy-900)', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <FileText size={14} /> Verified Evidence Citations ({answer.citations.length})
                    </h4>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {answer.citations.map((cit) => (
                        <div key={cit.chunk_id} className="citation-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 6 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                              <span className="badge badge-navy mono">[{cit.citation_id}]</span>
                              <strong style={{ fontSize: 13, color: 'var(--navy-900)' }}>{cit.source_filename}</strong>
                              <FileTypeBadge fileType={cit.file_type} />
                              <span className="badge badge-info">{cit.reference_label}</span>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                              <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                                rel {Math.round(cit.relevance_score * 100)}%
                              </span>
                              <span className="mono" style={{ fontSize: 10.5, color: 'var(--success-text)' }} title="DB-verified SHA-256 prefix">
                                SHA {cit.sha256_prefix.slice(0, 8)}…
                              </span>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                style={{ padding: '2px 7px', fontSize: 11 }}
                                onClick={() => handleInspectCitation(cit)}
                                title="Open exact source record in viewer"
                              >
                                <Eye size={11} /> Inspect
                              </button>
                            </div>
                          </div>
                          <div style={{ fontSize: 12.8, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                            “{cit.excerpt}”
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="card empty-state">
                <Info size={34} color="#1e3a8a" />
                <h3>Ask your first question across case evidence</h3>
                <p>
                  FORENSIQ performs hybrid retrieval across every parsed PDF page, CSV row, JSON record, DOCX paragraph, log line, and image EXIF tag — returning answers backed by verified citations.
                </p>
              </div>
            )}
          </div>

          {/* Query History Sidebar */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">
                <History size={15} /> Recent Queries ({history.length})
              </h3>
            </div>
            {history.length === 0 ? (
              <div style={{ fontSize: 12.5, color: 'var(--text-muted)', textAlign: 'center', padding: '18px 0' }}>
                No queries logged yet for this case.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 520, overflowY: 'auto' }}>
                {history.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    onClick={() =>
                      setAnswer({
                        query_id: h.id,
                        case_id: h.case_id,
                        question: h.question,
                        answer: h.answer,
                        sufficient_evidence: h.sufficient_evidence,
                        confidence_score: h.confidence_score,
                        retrieval_mode: h.retrieval_mode,
                        citations: h.citations,
                        contradiction_notes: [],
                        created_at: h.created_at,
                      })
                    }
                    style={{
                      textAlign: 'left',
                      background: 'var(--bg-subtle)',
                      border: '1px solid var(--border)',
                      borderRadius: 8,
                      padding: '10px 12px',
                      cursor: 'pointer',
                      fontFamily: 'inherit',
                    }}
                  >
                    <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--navy-900)', marginBottom: 4 }}>
                      {h.question}
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 11, color: 'var(--text-muted)' }}>
                      <span className={`badge ${h.sufficient_evidence ? 'badge-success' : 'badge-warning'}`} style={{ fontSize: 10 }}>
                        {h.sufficient_evidence ? `${h.citations.length} cited` : 'Insufficient'}
                      </span>
                      <span>{formatDateTime(h.created_at)}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Hybrid Search Results ({searchHits.length})</h3>
            {searchMode && <span className="badge badge-neutral">{renderModeBadge(searchMode)}</span>}
          </div>
          {searchHits.length === 0 ? (
            <div className="empty-state">
              <Search size={32} color="#94a3b8" />
              <h3>Run a search query</h3>
              <p>Try searching for an IP address, username, device ID, domain, or phrase across your preserved evidence files.</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {searchHits.map((hit) => (
                <div key={hit.chunk_id} className="citation-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                      <strong style={{ color: 'var(--navy-900)' }}>{hit.source_filename}</strong>
                      <FileTypeBadge fileType={hit.file_type} />
                      <span className="badge badge-navy">{hit.reference_label}</span>
                      {hit.is_exact_duplicate && <span className="badge badge-warning">EXACT DUP</span>}
                    </div>
                    <div className="mono" style={{ fontSize: 11, color: 'var(--text-muted)', display: 'flex', gap: 10 }}>
                      <span>Combined: <strong>{hit.score.toFixed(3)}</strong></span>
                      <span>BM25: {hit.bm25_score.toFixed(2)}</span>
                      <span>Vec: {hit.semantic_score.toFixed(2)}</span>
                    </div>
                  </div>
                  <div style={{ fontSize: 13, color: 'var(--text-primary)', whiteSpace: 'pre-wrap' }}>
                    {hit.content}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {inspectCit && (
        <div className="modal-backdrop" onClick={() => setInspectCit(null)}>
          <div className="modal" style={{ maxWidth: 820 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span className="badge badge-navy mono">[{inspectCit.citation_id}]</span>
                  <FileTypeBadge fileType={inspectCit.file_type} />
                  <h3 style={{ margin: 0, fontSize: 15.5, color: 'var(--navy-900)' }}>{inspectCit.source_filename}</h3>
                  <span className="badge badge-info">{inspectCit.reference_label}</span>
                </div>
                <div className="mono" style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                  DB-Verified SHA-256 Prefix: {inspectCit.sha256_prefix}…
                </div>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => setInspectCit(null)}>
                <X size={14} /> Close
              </button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {inspectCit.file_type === 'image' && (
                <div style={{ textAlign: 'center', background: 'var(--bg-subtle)', padding: 12, borderRadius: 10, border: '1px solid var(--border)' }}>
                  <img
                    src={api.getPreviewUrl(caseId, inspectCit.evidence_id)}
                    alt={inspectCit.source_filename}
                    style={{ maxWidth: '100%', maxHeight: 300, borderRadius: 6, objectFit: 'contain' }}
                  />
                </div>
              )}
              {inspectLoading ? (
                <div className="empty-state">Loading preserved source chunks...</div>
              ) : (
                inspectChunks.map((ch) => {
                  const isTarget = ch.id === inspectCit.chunk_id;
                  return (
                    <div
                      key={ch.id}
                      className="citation-card"
                      style={
                        isTarget
                          ? {
                              background: 'var(--navy-50)',
                              border: '2px solid var(--navy-900)',
                              borderLeftWidth: 5,
                            }
                          : undefined
                      }
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 5 }}>
                        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                          <span className="badge badge-navy">{ch.reference_label}</span>
                          {isTarget && <span className="badge badge-success">CITED SOURCE</span>}
                        </div>
                        {ch.timestamp_hint && (
                          <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                            {ch.timestamp_hint}
                          </span>
                        )}
                      </div>
                      <div style={{ fontSize: 13, color: 'var(--text-primary)', whiteSpace: 'pre-wrap' }}>
                        {ch.content}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
