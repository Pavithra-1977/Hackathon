import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  ShieldCheck,
  ShieldAlert,
  Download,
  Eye,
  Copy,
  Check,
  X,
  FileSearch,
  Lock,
} from 'lucide-react';
import { api, formatBytes, formatDateTime } from '../api/client';
import type { EvidenceChunk, EvidenceFile, IntegrityCheckResult, UploadSummary } from '../types';
import { FileTypeBadge } from '../components/Badge';

interface Props {
  caseId: string;
  onDataChanged: () => void;
}

const ACCEPTED_TYPES = '.pdf,.txt,.log,.md,.csv,.json,.docx,.png,.jpg,.jpeg,.bmp,.webp,.tiff,.tif';

export function EvidenceVaultPage({ caseId, onDataChanged }: Props) {
  const [evidence, setEvidence] = useState<EvidenceFile[]>([]);
  const [filterType, setFilterType] = useState<string>('all');
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [uploadSummary, setUploadSummary] = useState<UploadSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [verifyMap, setVerifyMap] = useState<Record<string, IntegrityCheckResult>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [inspectFile, setInspectFile] = useState<EvidenceFile | null>(null);
  const [inspectChunks, setInspectChunks] = useState<EvidenceChunk[]>([]);
  const [inspectLoading, setInspectLoading] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadEvidence = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listEvidence(caseId, filterType);
      setEvidence(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load evidence');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadEvidence();
  }, [caseId, filterType]);

  const handleUploadFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    setError(null);
    setUploadSummary(null);
    try {
      const files = Array.from(fileList);
      const res = await api.uploadEvidence(caseId, files);
      setUploadSummary(res);
      await loadEvidence();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleVerify = async (ev: EvidenceFile) => {
    try {
      const res = await api.verifyEvidence(caseId, ev.id);
      setVerifyMap((prev) => ({ ...prev, [ev.id]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed');
    }
  };

  const handleInspect = async (ev: EvidenceFile) => {
    setInspectFile(ev);
    setInspectLoading(true);
    setInspectChunks([]);
    try {
      const chunks = await api.getEvidenceChunks(caseId, ev.id);
      setInspectChunks(chunks);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load parsed records');
    } finally {
      setInspectLoading(false);
    }
  };

  const handleCopyHash = async (ev: EvidenceFile) => {
    await navigator.clipboard.writeText(ev.sha256_hash);
    setCopiedId(ev.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Upload Zone */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Lock size={16} /> Immutable Evidence Preservation Vault
            </h2>
            <p className="card-subtitle">
              Originals are hashed with SHA-256, stored read-only on disk, parsed by page/record, and scanned for exact & near-duplicates.
            </p>
          </div>
          <span className="badge badge-navy">Read-Only Preservation</span>
        </div>

        <div
          className={`dropzone ${dragging ? 'dragging' : ''}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleUploadFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={ACCEPTED_TYPES}
            style={{ display: 'none' }}
            onChange={(e) => handleUploadFiles(e.target.files)}
          />
          <UploadCloud size={34} color="#0f2557" />
          <div style={{ fontWeight: 700, fontSize: 15, color: 'var(--navy-900)', marginTop: 8 }}>
            {uploading ? 'Preserving, hashing & indexing evidence...' : 'Drop evidence files here or click to browse'}
          </div>
          <div style={{ fontSize: 12.5, color: 'var(--text-muted)', marginTop: 4 }}>
            Supports PDF, TXT, LOG, CSV, JSON, DOCX, PNG, JPG, BMP, WEBP, TIFF (up to 50 MB per file)
          </div>
        </div>

        {error && <div className="alert alert-danger" style={{ marginTop: 12 }}>{error}</div>}

        {uploadSummary && (
          <div
            className={`alert ${uploadSummary.errors.length > 0 ? 'alert-warning' : 'alert-success'}`}
            style={{ marginTop: 12, flexDirection: 'column', gap: 6 }}
          >
            <div style={{ fontWeight: 600 }}>
              Preserved {uploadSummary.uploaded.length} file(s).{' '}
              {uploadSummary.duplicates_detected > 0
                ? `${uploadSummary.duplicates_detected} duplicate / near-duplicate pair(s) detected in this case.`
                : 'No duplicates detected.'}
            </div>
            {uploadSummary.errors.map((e, i) => (
              <div key={i} style={{ fontSize: 12 }}>
                • <strong>{e.filename}</strong>: {e.error}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Evidence Table */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            Preserved Evidence Records ({evidence.length})
          </h3>
          <div className="tabs">
            {['all', 'pdf', 'text', 'csv', 'json', 'docx', 'image'].map((ft) => (
              <button
                key={ft}
                className={`tab-btn ${filterType === ft ? 'active' : ''}`}
                onClick={() => setFilterType(ft)}
              >
                {ft === 'all' ? 'All' : ft.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className="empty-state">Loading preserved evidence...</div>
        ) : evidence.length === 0 ? (
          <div className="empty-state">
            <FileSearch size={34} color="#94a3b8" />
            <h3>No evidence files in this view</h3>
            <p>Upload digital evidence files above. Original bytes are preserved untouched with cryptographic SHA-256 verification.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Type</th>
                  <th>Size</th>
                  <th>SHA-256 Digest</th>
                  <th>Parsed</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {evidence.map((ev) => {
                  const v = verifyMap[ev.id];
                  return (
                    <tr key={ev.id}>
                      <td>
                        <div style={{ fontWeight: 600, color: 'var(--navy-900)' }}>{ev.original_filename}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          Uploaded {formatDateTime(ev.uploaded_at)}
                        </div>
                      </td>
                      <td>
                        <FileTypeBadge fileType={ev.file_type} />
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {formatBytes(ev.file_size_bytes)}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <span className="mono" style={{ fontSize: 11.5, color: 'var(--text-secondary)' }} title={ev.sha256_hash}>
                            {ev.sha256_hash.slice(0, 14)}…{ev.sha256_hash.slice(-6)}
                          </span>
                          <button
                            className="btn btn-secondary btn-sm"
                            style={{ padding: '2px 5px' }}
                            title="Copy full SHA-256"
                            onClick={() => handleCopyHash(ev)}
                          >
                            {copiedId === ev.id ? <Check size={11} /> : <Copy size={11} />}
                          </button>
                        </div>
                        {ev.phash && (
                          <div className="mono" style={{ fontSize: 10.5, color: 'var(--text-muted)', marginTop: 2 }}>
                            pHash: {ev.phash}
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ fontSize: 12.5, fontWeight: 600 }}>{ev.chunk_count} chunks</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {ev.file_type === 'pdf'
                            ? `${ev.page_or_record_count} page(s)`
                            : ev.file_type === 'image'
                            ? `${ev.image_width}×${ev.image_height}px`
                            : `${ev.page_or_record_count} record(s)`}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-start' }}>
                          {ev.parse_status === 'PARSED' ? (
                            <span className="badge badge-success">PARSED</span>
                          ) : (
                            <span className="badge badge-danger" title={ev.parse_error ?? ''}>PARSE ERROR</span>
                          )}
                          {ev.is_exact_duplicate && (
                            <span className="badge badge-warning">EXACT DUP</span>
                          )}
                          {v && (
                            <span className={`badge ${v.verified ? 'badge-success' : 'badge-danger'}`}>
                              {v.verified ? <ShieldCheck size={11} /> : <ShieldAlert size={11} />}
                              {v.verified ? 'SHA MATCH' : 'TAMPERED'}
                            </span>
                          )}
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6 }}>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleInspect(ev)}
                            title="Inspect extracted pages/records"
                          >
                            <Eye size={13} /> Inspect
                          </button>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleVerify(ev)}
                            title="Verify SHA-256 against preserved original"
                          >
                            <ShieldCheck size={13} /> Verify
                          </button>
                          <a
                            className="btn btn-secondary btn-sm"
                            href={api.getDownloadUrl(caseId, ev.id)}
                            title="Download preserved original"
                            style={{ textDecoration: 'none' }}
                          >
                            <Download size={13} />
                          </a>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Inspect Modal */}
      {inspectFile && (
        <div className="modal-backdrop" onClick={() => setInspectFile(null)}>
          <div className="modal" style={{ maxWidth: 820 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <FileTypeBadge fileType={inspectFile.file_type} />
                  <h3 style={{ margin: 0, fontSize: 16, color: 'var(--navy-900)' }}>
                    {inspectFile.original_filename}
                  </h3>
                </div>
                <div className="mono" style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                  SHA-256: {inspectFile.sha256_hash}
                </div>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => setInspectFile(null)}>
                <X size={14} /> Close
              </button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {inspectFile.file_type === 'image' && (
                <div style={{ textAlign: 'center', background: 'var(--bg-subtle)', padding: 12, borderRadius: 10, border: '1px solid var(--border)' }}>
                  <img
                    src={api.getPreviewUrl(caseId, inspectFile.id)}
                    alt={inspectFile.original_filename}
                    style={{ maxWidth: '100%', maxHeight: 320, borderRadius: 6, objectFit: 'contain' }}
                  />
                </div>
              )}
              {inspectLoading ? (
                <div className="empty-state">Loading parsed records...</div>
              ) : inspectChunks.length === 0 ? (
                <div className="alert alert-warning">
                  No searchable text chunks extracted from this file.
                  {inspectFile.parse_error ? ` Error: ${inspectFile.parse_error}` : ''}
                </div>
              ) : (
                inspectChunks.map((ch) => (
                  <div key={ch.id} className="citation-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                      <span className="badge badge-navy">{ch.reference_label}</span>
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
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
