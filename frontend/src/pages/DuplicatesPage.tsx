import React, { useEffect, useState } from 'react';
import { Copy, RefreshCw, Image as ImageIcon, CheckCircle2, AlertTriangle } from 'lucide-react';
import { api, formatBytes } from '../api/client';
import type { DuplicatePair } from '../types';
import { FileTypeBadge } from '../components/Badge';

interface Props {
  caseId: string;
}

export function DuplicatesPage({ caseId }: Props) {
  const [pairs, setPairs] = useState<DuplicatePair[]>([]);
  const [loading, setLoading] = useState(true);
  const [rescanning, setRescanning] = useState(false);
  const [threshold, setThreshold] = useState(10);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<'all' | 'EXACT_SHA256' | 'NEAR_IMAGE_PHASH'>('all');

  const loadDuplicates = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listDuplicates(caseId);
      setPairs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load duplicate pairs');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDuplicates();
  }, [caseId]);

  const handleRescan = async () => {
    setRescanning(true);
    setError(null);
    try {
      await api.rescanDuplicates(caseId, threshold);
      await loadDuplicates();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rescan failed');
    } finally {
      setRescanning(false);
    }
  };

  const exactCount = pairs.filter((p) => p.duplicate_type === 'EXACT_SHA256').length;
  const nearCount = pairs.filter((p) => p.duplicate_type === 'NEAR_IMAGE_PHASH').length;
  const filtered = filter === 'all' ? pairs : pairs.filter((p) => p.duplicate_type === filter);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="grid-3">
        <div className="stat-card">
          <div>
            <div className="stat-label">Total Duplicate Pairs</div>
            <div className="stat-value">{pairs.length}</div>
            <div className="stat-foot">FOR05 automated scan results</div>
          </div>
          <div className="stat-icon">
            <Copy size={20} />
          </div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Exact SHA-256 Matches</div>
            <div className="stat-value">{exactCount}</div>
            <div className="stat-foot">Bit-for-bit identical files</div>
          </div>
          <div className="stat-icon" style={{ background: 'var(--danger-bg)', color: 'var(--danger-text)' }}>
            <AlertTriangle size={20} />
          </div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Near-Duplicate Images</div>
            <div className="stat-value">{nearCount}</div>
            <div className="stat-foot">Perceptual hash (pHash ≤ {threshold})</div>
          </div>
          <div className="stat-icon" style={{ background: 'var(--warning-bg)', color: 'var(--warning-text)' }}>
            <ImageIcon size={20} />
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div className="tabs">
            <button className={`tab-btn ${filter === 'all' ? 'active' : ''}`} onClick={() => setFilter('all')}>
              All ({pairs.length})
            </button>
            <button
              className={`tab-btn ${filter === 'EXACT_SHA256' ? 'active' : ''}`}
              onClick={() => setFilter('EXACT_SHA256')}
            >
              Exact SHA-256 ({exactCount})
            </button>
            <button
              className={`tab-btn ${filter === 'NEAR_IMAGE_PHASH' ? 'active' : ''}`}
              onClick={() => setFilter('NEAR_IMAGE_PHASH')}
            >
              Near-Duplicate Images ({nearCount})
            </button>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
              pHash Max Distance:
              <input
                type="range"
                min={2}
                max={20}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
                style={{ width: 90 }}
              />
              <span className="mono" style={{ fontWeight: 700, color: 'var(--navy-900)', minWidth: 22 }}>
                {threshold}
              </span>
            </label>
            <button className="btn btn-primary btn-sm" onClick={handleRescan} disabled={rescanning}>
              <RefreshCw size={13} />
              {rescanning ? 'Scanning...' : 'Rescan Case'}
            </button>
          </div>
        </div>

        {error && <div className="alert alert-danger" style={{ marginBottom: 12 }}>{error}</div>}

        {loading ? (
          <div className="empty-state">Scanning duplicate pairs...</div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <CheckCircle2 size={36} color="#047857" />
            <h3>No duplicate pairs found</h3>
            <p>All preserved evidence files in this filter appear unique under the current SHA-256 and pHash (≤ {threshold}) thresholds.</p>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {filtered.map((pair) => {
              const isExact = pair.duplicate_type === 'EXACT_SHA256';
              const pct = Math.round(pair.similarity_score * 1000) / 10;
              return (
                <div
                  key={pair.id}
                  style={{
                    border: '1px solid var(--border-strong)',
                    borderLeft: `4px solid ${isExact ? '#b91c1c' : '#b45309'}`,
                    borderRadius: 10,
                    padding: 16,
                    background: '#fcfdff',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className={`badge ${isExact ? 'badge-danger' : 'badge-warning'}`}>
                        {isExact ? 'EXACT DUPLICATE (SHA-256)' : 'NEAR-DUPLICATE IMAGE (pHash)'}
                      </span>
                      <span className="mono" style={{ fontSize: 12, fontWeight: 700, color: 'var(--navy-900)' }}>
                        {pct}% similarity
                      </span>
                      {pair.hamming_distance !== null && (
                        <span className="badge badge-neutral mono">
                          Hamming Δ = {pair.hamming_distance}/64
                        </span>
                      )}
                    </div>
                    <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{pair.details}</span>
                  </div>

                  <div style={{ width: '100%', height: 6, background: '#e2e8f0', borderRadius: 999, marginBottom: 14, overflow: 'hidden' }}>
                    <div
                      style={{
                        width: `${pct}%`,
                        height: '100%',
                        background: isExact ? '#b91c1c' : '#d97706',
                        borderRadius: 999,
                      }}
                    />
                  </div>

                  <div className="grid-2" style={{ gap: 14 }}>
                    {[
                      { label: 'Canonical / First Seen', file: pair.source_file },
                      { label: 'Matched / Duplicate', file: pair.matched_file },
                    ].map(({ label, file }) => (
                      <div
                        key={file.id}
                        style={{
                          background: '#ffffff',
                          border: '1px solid var(--border)',
                          borderRadius: 8,
                          padding: 12,
                          display: 'flex',
                          gap: 12,
                          alignItems: 'flex-start',
                        }}
                      >
                        {file.file_type === 'image' && (
                          <img
                            src={api.getPreviewUrl(caseId, file.id)}
                            alt={file.original_filename}
                            style={{
                              width: 84,
                              height: 84,
                              objectFit: 'cover',
                              borderRadius: 6,
                              border: '1px solid var(--border)',
                              flexShrink: 0,
                              background: '#f8fafc',
                            }}
                          />
                        )}
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div style={{ fontSize: 10.5, textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-muted)', fontWeight: 700 }}>
                            {label}
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 3, flexWrap: 'wrap' }}>
                            <strong style={{ color: 'var(--navy-900)', wordBreak: 'break-all' }}>{file.original_filename}</strong>
                            <FileTypeBadge fileType={file.file_type} />
                          </div>
                          <div className="mono" style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 5 }}>
                            Size: {formatBytes(file.file_size_bytes)}
                            {file.image_width ? ` · ${file.image_width}×${file.image_height}px` : ''}
                          </div>
                          <div className="mono" style={{ fontSize: 10.5, color: 'var(--text-muted)', marginTop: 3, wordBreak: 'break-all' }}>
                            SHA-256: {file.sha256_hash.slice(0, 24)}…
                          </div>
                          {file.phash && (
                            <div className="mono" style={{ fontSize: 10.5, color: 'var(--navy-700)', marginTop: 2 }}>
                              pHash: {file.phash}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
