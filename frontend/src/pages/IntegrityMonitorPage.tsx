import React, { useEffect, useState } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  Lock,
  RefreshCw,
  Clock,
  History,
  AlertTriangle,
} from 'lucide-react';
import { api, formatBytes, formatDateTime } from '../api/client';
import type { IntegrityHistoryItem, IntegrityMonitorResponse } from '../types';
import { FileTypeBadge } from '../components/Badge';

interface Props {
  caseId: string;
  onDataChanged?: () => void;
}

export function IntegrityMonitorPage({ caseId, onDataChanged }: Props) {
  const [monitor, setMonitor] = useState<IntegrityMonitorResponse | null>(null);
  const [history, setHistory] = useState<IntegrityHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [scanningAll, setScanningAll] = useState(false);
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [historyFileFilter, setHistoryFileFilter] = useState<string>('');
  const [failedOnly, setFailedOnly] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = async (fileFilter = historyFileFilter, onlyFailed = failedOnly) => {
    setError(null);
    try {
      const [mon, hist] = await Promise.all([
        api.getIntegrityMonitor(caseId),
        api.getIntegrityHistory(caseId, {
          evidence_id: fileFilter || undefined,
          failed_only: onlyFailed,
        }),
      ]);
      setMonitor(mon);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load integrity monitor');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    loadAll();
  }, [caseId]);

  useEffect(() => {
    if (!loading) {
      api
        .getIntegrityHistory(caseId, {
          evidence_id: historyFileFilter || undefined,
          failed_only: failedOnly,
        })
        .then(setHistory)
        .catch(() => {});
    }
  }, [historyFileFilter, failedOnly]);

  const handleVerifyAll = async () => {
    setScanningAll(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.verifyAllIntegrity(caseId);
      setMonitor(res);
      const hist = await api.getIntegrityHistory(caseId, {
        evidence_id: historyFileFilter || undefined,
        failed_only: failedOnly,
      });
      setHistory(hist);
      setNotice(
        res.tampered_count + res.missing_count > 0
          ? `Alert: ${res.tampered_count} modified and ${res.missing_count} missing file(s) detected!`
          : `Batch scan complete: ${res.verified_count}/${res.total_files} preserved files match original SHA-256 hashes.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Batch integrity check failed');
    } finally {
      setScanningAll(false);
    }
  };

  const handleVerifyOne = async (evidenceId: string) => {
    setVerifyingId(evidenceId);
    setError(null);
    setNotice(null);
    try {
      const res = await api.verifyEvidence(caseId, evidenceId);
      setNotice(res.message);
      await loadAll();
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Integrity check failed');
    } finally {
      setVerifyingId(null);
    }
  };

  if (loading) return <div className="card empty-state">Loading Evidence Integrity Monitor...</div>;
  if (!monitor) return <div className="alert alert-danger">{error || 'Unable to load monitor'}</div>;

  const alertCount = monitor.tampered_count + monitor.missing_count;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* KPI strip */}
      <div className="grid-4">
        <div className="stat-card">
          <div>
            <div className="stat-label">Total Preserved</div>
            <div className="stat-value">{monitor.total_files}</div>
            <div className="stat-foot">{monitor.total_checks} logged verification(s)</div>
          </div>
          <div className="stat-icon"><Lock size={19} /></div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Verified Match</div>
            <div className="stat-value" style={{ color: 'var(--success-text)' }}>{monitor.verified_count}</div>
            <div className="stat-foot">SHA-256 matches upload</div>
          </div>
          <div className="stat-icon" style={{ background: 'var(--success-bg)', color: 'var(--success-text)' }}>
            <ShieldCheck size={20} />
          </div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Modified / Missing</div>
            <div className="stat-value" style={{ color: alertCount > 0 ? 'var(--danger-text)' : 'var(--navy-900)' }}>
              {alertCount}
            </div>
            <div className="stat-foot">
              {monitor.tampered_count} modified · {monitor.missing_count} missing
            </div>
          </div>
          <div
            className="stat-icon"
            style={{
              background: alertCount > 0 ? 'var(--danger-bg)' : 'var(--navy-50)',
              color: alertCount > 0 ? 'var(--danger-text)' : 'var(--navy-900)',
            }}
          >
            <ShieldAlert size={20} />
          </div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Unchecked</div>
            <div className="stat-value">{monitor.unchecked_count}</div>
            <div className="stat-foot">Awaiting verification scan</div>
          </div>
          <div className="stat-icon"><Clock size={19} /></div>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {notice && (
        <div className={`alert ${alertCount > 0 || notice.includes('Alert') || notice.includes('NOT') ? 'alert-danger' : 'alert-success'}`}>
          {alertCount > 0 ? <AlertTriangle size={16} /> : <ShieldCheck size={16} />}
          <span>{notice}</span>
        </div>
      )}

      {/* Per-File Integrity Table */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h2 className="card-title"><ShieldCheck size={16} /> SHA-256 Evidence Integrity Status</h2>
            <p className="card-subtitle">
              Re-computes cryptographic digests directly against read-only preserved originals on disk to detect post-upload modification.
            </p>
          </div>
          <button className="btn btn-primary" onClick={handleVerifyAll} disabled={scanningAll || monitor.total_files === 0}>
            <RefreshCw size={14} />
            {scanningAll ? 'Verifying All...' : 'Verify All Hashes'}
          </button>
        </div>

        {monitor.items.length === 0 ? (
          <div className="empty-state">No evidence files uploaded yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Type / Size</th>
                  <th>Expected SHA-256</th>
                  <th>Status</th>
                  <th>Vault Lock</th>
                  <th>Last Checked</th>
                  <th style={{ textAlign: 'right' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {monitor.items.map((item) => {
                  const statusBadge =
                    item.status === 'VERIFIED'
                      ? 'badge badge-success'
                      : item.status === 'UNCHECKED'
                      ? 'badge badge-neutral'
                      : 'badge badge-danger';
                  return (
                    <tr key={item.evidence_id}>
                      <td>
                        <div style={{ fontWeight: 600, color: 'var(--navy-900)' }}>{item.original_filename}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {item.check_count} check(s) logged
                        </div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <FileTypeBadge fileType={item.file_type} />
                          <span className="mono" style={{ fontSize: 11.5 }}>{formatBytes(item.file_size_bytes)}</span>
                        </div>
                      </td>
                      <td>
                        <div className="mono" style={{ fontSize: 11.5 }} title={item.expected_sha256}>
                          {item.expected_sha256.slice(0, 16)}…{item.expected_sha256.slice(-6)}
                        </div>
                        {item.status === 'TAMPERED' && item.last_actual_sha256 && (
                          <div className="mono" style={{ fontSize: 10.5, color: 'var(--danger-text)', marginTop: 2 }}>
                            Actual: {item.last_actual_sha256.slice(0, 16)}…
                          </div>
                        )}
                      </td>
                      <td>
                        <span className={statusBadge}>
                          {item.status === 'VERIFIED' ? <ShieldCheck size={11} /> : item.status === 'UNCHECKED' ? null : <ShieldAlert size={11} />}
                          {item.status}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${item.is_read_only ? 'badge-navy' : 'badge-warning'}`}>
                          <Lock size={10} /> {item.is_read_only ? 'READ-ONLY' : 'WRITABLE'}
                        </span>
                      </td>
                      <td className="mono" style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                        {item.last_checked_at ? formatDateTime(item.last_checked_at) : 'Never'}
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleVerifyOne(item.evidence_id)}
                          disabled={verifyingId === item.evidence_id}
                        >
                          <ShieldCheck size={12} />
                          {verifyingId === item.evidence_id ? 'Checking...' : 'Re-Verify'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Integrity Verification History */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h3 className="card-title"><History size={15} /> Integrity Verification History ({history.length})</h3>
            <p className="card-subtitle">Immutable audit trail of every SHA-256 verification performed on this case.</p>
          </div>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <select
              className="select"
              style={{ width: 'auto', fontSize: 12, padding: '5px 10px' }}
              value={historyFileFilter}
              onChange={(e) => setHistoryFileFilter(e.target.value)}
            >
              <option value="">All evidence files</option>
              {monitor.items.map((it) => (
                <option key={it.evidence_id} value={it.evidence_id}>
                  {it.original_filename}
                </option>
              ))}
            </select>
            <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}>
              <input type="checkbox" checked={failedOnly} onChange={(e) => setFailedOnly(e.target.checked)} />
              Failures only
            </label>
          </div>
        </div>

        {history.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--text-muted)', padding: '14px 0' }}>
            No matching verification events logged yet.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Checked At</th>
                  <th>Evidence File</th>
                  <th>Result</th>
                  <th>Expected SHA-256</th>
                  <th>Actual SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id}>
                    <td className="mono" style={{ fontSize: 11.5, whiteSpace: 'nowrap' }}>
                      {formatDateTime(h.checked_at)}
                    </td>
                    <td style={{ fontWeight: 600, color: 'var(--navy-900)' }}>{h.filename}</td>
                    <td>
                      <span className={`badge ${h.verified ? 'badge-success' : 'badge-danger'}`}>
                        {h.verified ? 'MATCH' : h.actual_sha256 === 'MISSING_FILE' ? 'MISSING' : 'MISMATCH'}
                      </span>
                    </td>
                    <td className="mono" style={{ fontSize: 11 }} title={h.expected_sha256}>
                      {h.expected_sha256.slice(0, 18)}…
                    </td>
                    <td className="mono" style={{ fontSize: 11, color: h.verified ? 'var(--success-text)' : 'var(--danger-text)' }} title={h.actual_sha256}>
                      {h.actual_sha256 === 'MISSING_FILE' ? 'MISSING_FILE' : `${h.actual_sha256.slice(0, 18)}…`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
