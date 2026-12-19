import React, { useEffect, useState } from 'react';
import {
  FileStack,
  Copy,
  ShieldCheck,
  AlertTriangle,
  Sparkles,
  Clock,
  Network,
  ArrowRight,
  ScrollText,
  FileDown,
} from 'lucide-react';
import { api, formatBytes, formatDateTime } from '../api/client';
import type { CaseDashboard } from '../types';
import { CaseStatusBadge } from '../components/Badge';

interface Props {
  caseId: string;
  onNavigate: (tab: string) => void;
}

export function DashboardPage({ caseId, onNavigate }: Props) {
  const [data, setData] = useState<CaseDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getDashboard(caseId)
      .then((res) => setData(res))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard'))
      .finally(() => setLoading(false));
  }, [caseId]);

  if (loading) return <div className="card empty-state">Loading investigation dashboard...</div>;
  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!data) return null;

  const totalDuplicates = data.exact_duplicate_pairs + data.near_duplicate_pairs;
  const maxTypeCount = Math.max(1, ...Object.values(data.file_type_breakdown));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Case Banner */}
      <div
        className="card"
        style={{
          background: 'linear-gradient(125deg, #0f2557 0%, #1e3a8a 100%)',
          color: '#ffffff',
          border: 'none',
          padding: '22px 26px',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 16 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span className="mono" style={{ fontSize: 12, background: 'rgba(255,255,255,0.16)', padding: '2px 9px', borderRadius: 999 }}>
                {data.case.case_number}
              </span>
              <CaseStatusBadge status={data.case.status} />
            </div>
            <h2 style={{ margin: '10px 0 4px', fontSize: 22, fontWeight: 800, color: '#ffffff' }}>{data.case.title}</h2>
            <p style={{ margin: 0, fontSize: 13.5, color: '#cbd8f5', maxWidth: 680 }}>
              {data.case.description || 'Active digital forensics investigation workspace.'}
            </p>
            <div style={{ marginTop: 10, fontSize: 12, color: '#9bb6ea' }}>
              Lead Investigator: <strong style={{ color: '#fff' }}>{data.case.investigator}</strong> · Total Volume:{' '}
              <strong style={{ color: '#fff' }}>{formatBytes(data.total_bytes)}</strong> · Indexed Chunks:{' '}
              <strong style={{ color: '#fff' }}>{data.total_chunks}</strong>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-secondary" onClick={() => onNavigate('evidence')}>
              Upload Evidence
            </button>
            <a className="btn btn-secondary" href={api.getReportPdfUrl(caseId)} style={{ textDecoration: 'none' }}>
              <FileDown size={14} /> Export PDF
            </a>
            <button className="btn" style={{ background: '#ffffff', color: '#0f2557' }} onClick={() => onNavigate('query')}>
              <Sparkles size={14} /> Ask ForensicQuery
            </button>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      {(data.tampered_files ?? 0) > 0 && (
        <div className="alert alert-danger" style={{ cursor: 'pointer' }} onClick={() => onNavigate('integrity')}>
          <AlertTriangle size={16} />
          <span>
            <strong>Integrity Alert:</strong> {data.tampered_files} preserved evidence file(s) failed SHA-256 verification. Click to inspect in the Integrity Monitor.
          </span>
        </div>
      )}
      <div className="grid-4">
        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('evidence')}>
          <div>
            <div className="stat-label">Evidence Files</div>
            <div className="stat-value">{data.total_files}</div>
            <div className="stat-foot">{data.verified_files} SHA-256 verified</div>
          </div>
          <div className="stat-icon"><FileStack size={20} /></div>
        </div>

        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('duplicates')}>
          <div>
            <div className="stat-label">Duplicates (FOR05)</div>
            <div className="stat-value" style={{ color: totalDuplicates > 0 ? 'var(--warning-text)' : 'var(--navy-900)' }}>
              {totalDuplicates}
            </div>
            <div className="stat-foot">
              {data.exact_duplicate_pairs} exact · {data.near_duplicate_pairs} near-image
            </div>
          </div>
          <div className="stat-icon" style={{ background: totalDuplicates > 0 ? 'var(--warning-bg)' : 'var(--navy-50)', color: totalDuplicates > 0 ? 'var(--warning-text)' : 'var(--navy-900)' }}>
            <Copy size={20} />
          </div>
        </div>

        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('correlation')}>
          <div>
            <div className="stat-label">Contradictions</div>
            <div className="stat-value" style={{ color: data.contradiction_count > 0 ? 'var(--danger-text)' : 'var(--navy-900)' }}>
              {data.contradiction_count}
            </div>
            <div className="stat-foot">{data.entity_count} entities mapped</div>
          </div>
          <div className="stat-icon" style={{ background: data.contradiction_count > 0 ? 'var(--danger-bg)' : 'var(--navy-50)', color: data.contradiction_count > 0 ? 'var(--danger-text)' : 'var(--navy-900)' }}>
            <AlertTriangle size={20} />
          </div>
        </div>

        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('timeline')}>
          <div>
            <div className="stat-label">Timeline Events</div>
            <div className="stat-value">{data.timeline_event_count}</div>
            <div className="stat-foot">{data.total_queries} AI queries logged</div>
          </div>
          <div className="stat-icon"><Clock size={20} /></div>
        </div>
      </div>

      {/* Breakdown & Quick Actions */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title"><FileStack size={15} /> Evidence Format Breakdown</h3>
          </div>
          {Object.keys(data.file_type_breakdown).length === 0 ? (
            <div style={{ fontSize: 13, color: 'var(--text-muted)', padding: '16px 0' }}>
              No files uploaded yet. Go to Evidence Vault to ingest PDF, TXT, CSV, JSON, DOCX, or images.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
              {Object.entries(data.file_type_breakdown)
                .sort((a, b) => b[1] - a[1])
                .map(([ft, cnt]) => (
                  <div key={ft}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, marginBottom: 4 }}>
                      <span style={{ fontWeight: 600, color: 'var(--navy-900)', textTransform: 'uppercase' }}>{ft}</span>
                      <span className="mono" style={{ color: 'var(--text-secondary)' }}>{cnt} file(s)</span>
                    </div>
                    <div style={{ width: '100%', height: 8, background: '#edf2f7', borderRadius: 999, overflow: 'hidden' }}>
                      <div style={{ width: `${(cnt / maxTypeCount) * 100}%`, height: '100%', background: 'var(--navy-900)', borderRadius: 999 }} />
                    </div>
                  </div>
                ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title"><ShieldCheck size={15} /> Investigation Modules</h3>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {[
              { id: 'integrity', icon: <ShieldCheck size={16} />, title: 'Evidence Integrity Monitor', desc: 'Batch SHA-256 verification, tamper alerts & audit history' },
              { id: 'query', icon: <Sparkles size={16} />, title: 'ForensicQuery AI (FOR06)', desc: 'Hybrid retrieval Q&A with DB-verified page/record citations' },
              { id: 'duplicates', icon: <Copy size={16} />, title: 'Duplicate Detection (FOR05)', desc: 'Exact SHA-256 & perceptual hash (pHash) near-duplicate image scan' },
              { id: 'correlation', icon: <Network size={16} />, title: 'Correlation & Contradictions', desc: 'Interactive entity/file graph & AI discrepancy review' },
              { id: 'reports', icon: <FileDown size={16} />, title: 'Forensic PDF Reports & Notes', desc: 'Structured court-ready PDF export with separated findings' },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onNavigate(m.id)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12,
                  padding: '10px 12px',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border)',
                  borderRadius: 10,
                  textAlign: 'left',
                  cursor: 'pointer',
                  fontFamily: 'inherit',
                }}
              >
                <div className="stat-icon" style={{ width: 34, height: 34 }}>{m.icon}</div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontWeight: 700, fontSize: 13, color: 'var(--navy-900)' }}>{m.title}</div>
                  <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{m.desc}</div>
                </div>
                <ArrowRight size={15} color="#64748b" />
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Chain of Custody Log */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title"><ScrollText size={15} /> Chain of Custody Audit Trail</h3>
          <span className="badge badge-neutral">Latest {data.recent_custody_logs.length} Events</span>
        </div>
        {data.recent_custody_logs.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No custody events recorded yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Details</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_custody_logs.map((log) => (
                  <tr key={log.id}>
                    <td><span className="badge badge-navy mono">{log.action}</span></td>
                    <td style={{ fontSize: 12.5 }}>{log.actor}</td>
                    <td style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>{log.details}</td>
                    <td className="mono" style={{ fontSize: 11.5, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                      {formatDateTime(log.created_at)}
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
