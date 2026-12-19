import React, { useState } from 'react';
import { FolderPlus, Briefcase, ArrowRight, CheckCircle2 } from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import type { CaseItem } from '../types';
import { CaseStatusBadge } from '../components/Badge';

interface Props {
  cases: CaseItem[];
  activeCaseId: string | null;
  onSelectCase: (id: string) => void;
  onCasesChanged: (selectId?: string) => Promise<void>;
  onNavigate: (tab: string) => void;
}

export function CasesPage({ cases, activeCaseId, onSelectCase, onCasesChanged, onNavigate }: Props) {
  const [showCreate, setShowCreate] = useState(cases.length === 0);
  const [title, setTitle] = useState('');
  const [caseNumber, setCaseNumber] = useState('');
  const [investigator, setInvestigator] = useState('Lead Investigator');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createCase({
        title: title.trim(),
        case_number: caseNumber.trim() || undefined,
        investigator: investigator.trim() || 'Lead Investigator',
        description: description.trim(),
      });
      setTitle('');
      setCaseNumber('');
      setDescription('');
      setShowCreate(false);
      await onCasesChanged(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create case');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStatusChange = async (caseId: string, status: CaseItem['status']) => {
    try {
      await api.updateCase(caseId, { status });
      await onCasesChanged(activeCaseId ?? caseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update case status');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18, color: 'var(--navy-900)' }}>Investigation Cases</h2>
          <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--text-muted)' }}>
            Each case isolates its immutable evidence vault, SHA-256 chain of custody, duplicate index, and AI queries.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowCreate((v) => !v)}>
          <FolderPlus size={15} />
          {showCreate ? 'Close Form' : 'New Case'}
        </button>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {showCreate && (
        <form className="card" onSubmit={handleCreate}>
          <div className="card-header">
            <h3 className="card-title">
              <Briefcase size={16} /> Initialize New Forensic Case
            </h3>
          </div>
          <div className="grid-2">
            <div className="form-group">
              <label className="form-label">Case Title *</label>
              <input
                className="input"
                placeholder="e.g., Operation Meridian — Insider Exfiltration"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                minLength={2}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Case Number (optional, auto-generated)</label>
              <input
                className="input mono"
                placeholder="e.g., FRQ-2026-001"
                value={caseNumber}
                onChange={(e) => setCaseNumber(e.target.value)}
              />
            </div>
          </div>
          <div className="grid-2">
            <div className="form-group">
              <label className="form-label">Lead Investigator</label>
              <input
                className="input"
                value={investigator}
                onChange={(e) => setInvestigator(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Incident Scope / Description</label>
              <input
                className="input"
                placeholder="Summary of suspected incident and evidence scope..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Creating...' : 'Create Investigation Case'}
            </button>
          </div>
        </form>
      )}

      {cases.length === 0 ? (
        <div className="card empty-state">
          <Briefcase size={36} color="#94a3b8" />
          <h3>No cases created yet</h3>
          <p>Create your first investigation case above to begin preserving evidence files and running forensic queries.</p>
        </div>
      ) : (
        <div className="grid-2">
          {cases.map((c) => {
            const isActive = c.id === activeCaseId;
            return (
              <div
                key={c.id}
                className="card"
                style={{
                  borderColor: isActive ? 'var(--navy-900)' : 'var(--border)',
                  borderWidth: isActive ? 2 : 1,
                }}
              >
                <div className="card-header">
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className="mono" style={{ fontSize: 12, fontWeight: 700, color: 'var(--navy-700)' }}>
                        {c.case_number}
                      </span>
                      <CaseStatusBadge status={c.status} />
                      {isActive && (
                        <span className="badge badge-navy">
                          <CheckCircle2 size={11} /> ACTIVE
                        </span>
                      )}
                    </div>
                    <h3 style={{ margin: '6px 0 0', fontSize: 16, color: 'var(--navy-900)' }}>{c.title}</h3>
                  </div>
                </div>
                <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: '0 0 14px', minHeight: 36 }}>
                  {c.description || 'No description provided.'}
                </p>
                <div className="grid-3" style={{ marginBottom: 14, gap: 10 }}>
                  <div style={{ background: 'var(--bg-subtle)', padding: '8px 10px', borderRadius: 8 }}>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Evidence</div>
                    <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--navy-900)' }}>{c.evidence_count}</div>
                  </div>
                  <div style={{ background: 'var(--bg-subtle)', padding: '8px 10px', borderRadius: 8 }}>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Indexed Chunks</div>
                    <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--navy-900)' }}>{c.chunk_count}</div>
                  </div>
                  <div style={{ background: 'var(--bg-subtle)', padding: '8px 10px', borderRadius: 8 }}>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Dup Pairs</div>
                    <div style={{ fontSize: 18, fontWeight: 700, color: c.duplicate_count > 0 ? 'var(--warning-text)' : 'var(--navy-900)' }}>
                      {c.duplicate_count}
                    </div>
                  </div>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12, color: 'var(--text-muted)', paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                  <div>
                    <strong>{c.investigator}</strong> · {formatDateTime(c.created_at)}
                  </div>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <select
                      className="select"
                      style={{ width: 'auto', padding: '4px 8px', fontSize: 11.5 }}
                      value={c.status}
                      onChange={(e) => handleStatusChange(c.id, e.target.value as CaseItem['status'])}
                    >
                      <option value="OPEN">OPEN</option>
                      <option value="UNDER_REVIEW">UNDER REVIEW</option>
                      <option value="CLOSED">CLOSED</option>
                    </select>
                    <button
                      className="btn btn-primary btn-sm"
                      onClick={() => {
                        onSelectCase(c.id);
                        onNavigate('evidence');
                      }}
                    >
                      Open Vault <ArrowRight size={13} />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
