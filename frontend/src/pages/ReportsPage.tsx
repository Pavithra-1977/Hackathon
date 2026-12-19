import React, { useEffect, useState } from 'react';
import {
  FileDown,
  NotebookPen,
  Plus,
  Trash2,
  ShieldCheck,
  AlertTriangle,
  Sparkles,
  FileText,
} from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import type { CaseDashboard, CorrelationResponse, InvestigatorNoteItem } from '../types';

interface Props {
  caseId: string;
}

const NOTE_BADGE: Record<string, string> = {
  FINDING: 'badge badge-success',
  OBSERVATION: 'badge badge-info',
  ACTION_ITEM: 'badge badge-warning',
  CHAIN_NOTE: 'badge badge-navy',
};

export function ReportsPage({ caseId }: Props) {
  const [notes, setNotes] = useState<InvestigatorNoteItem[]>([]);
  const [dashboard, setDashboard] = useState<CaseDashboard | null>(null);
  const [corr, setCorr] = useState<CorrelationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [category, setCategory] = useState<InvestigatorNoteItem['category']>('FINDING');
  const [author, setAuthor] = useState('Lead Investigator');
  const [saving, setSaving] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [n, d, c] = await Promise.all([
        api.listNotes(caseId),
        api.getDashboard(caseId),
        api.getCorrelation(caseId),
      ]);
      setNotes(n);
      setDashboard(d);
      setCorr(c);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load report data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [caseId]);

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await api.createNote(caseId, {
        title: title.trim(),
        content: content.trim(),
        category,
        author: author.trim() || 'Lead Investigator',
      });
      setTitle('');
      setContent('');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save note');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteNote = async (noteId: string) => {
    try {
      await api.deleteNote(caseId, noteId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete note');
    }
  };

  const confirmedCount = corr?.contradictions.filter((c) => c.review_status === 'CONFIRMED_CONTRADICTION').length ?? 0;
  const possibleCount = corr?.contradictions.filter((c) => c.review_status === 'POSSIBLE_DISCREPANCY').length ?? 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Report Generator Card */}
      <div className="card" style={{ borderLeft: '4px solid var(--navy-900)' }}>
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h2 className="card-title"><FileText size={17} /> Automated Forensic Report Generator (PDF)</h2>
            <p className="card-subtitle">
              Exports a structured ReportLab PDF containing case details, full SHA-256 inventory &amp; integrity status, FOR05 duplicate groups, UTC-normalized timeline, chain of custody, and separated Confirmed vs AI-Generated sections.
            </p>
          </div>
          <a
            className="btn btn-primary"
            href={api.getReportPdfUrl(caseId)}
            style={{ textDecoration: 'none', padding: '10px 18px' }}
          >
            <FileDown size={16} /> Generate &amp; Download PDF Report
          </a>
        </div>

        {dashboard && (
          <div className="grid-4" style={{ gap: 12 }}>
            <div style={{ background: 'var(--navy-50)', padding: 12, borderRadius: 10, border: '1px solid #d7e3f7' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Inventory &amp; Integrity</div>
              <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--navy-900)', marginTop: 3 }}>
                {dashboard.verified_files}/{dashboard.total_files} verified
              </div>
              <div style={{ fontSize: 11.5, color: (dashboard.tampered_files ?? 0) > 0 ? 'var(--danger-text)' : 'var(--text-secondary)' }}>
                {dashboard.tampered_files ?? 0} alert(s) · {dashboard.exact_duplicate_pairs + dashboard.near_duplicate_pairs} dup pair(s)
              </div>
            </div>
            <div style={{ background: 'var(--success-bg)', padding: 12, borderRadius: 10, border: '1px solid var(--success-border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--success-text)', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 4 }}>
                <ShieldCheck size={12} /> Confirmed Findings
              </div>
              <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--success-text)', marginTop: 3 }}>
                {confirmedCount + notes.length}
              </div>
              <div style={{ fontSize: 11.5, color: '#065f46' }}>
                {confirmedCount} confirmed conflict(s) · {notes.length} note(s)
              </div>
            </div>
            <div style={{ background: 'var(--warning-bg)', padding: 12, borderRadius: 10, border: '1px solid var(--warning-border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--warning-text)', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: 4 }}>
                <Sparkles size={12} /> AI Observations
              </div>
              <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--warning-text)', marginTop: 3 }}>
                {possibleCount + dashboard.total_queries}
              </div>
              <div style={{ fontSize: 11.5, color: '#92400e' }}>
                {possibleCount} possible discrepancy · {dashboard.total_queries} AI Q&amp;A
              </div>
            </div>
            <div style={{ background: 'var(--bg-subtle)', padding: 12, borderRadius: 10, border: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Timeline Events</div>
              <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--navy-900)', marginTop: 3 }}>
                {dashboard.timeline_event_count}
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
                UTC normalized · non-duplicate only
              </div>
            </div>
          </div>
        )}

        <div className="alert alert-info" style={{ marginTop: 14, fontSize: 12.5 }}>
          <AlertTriangle size={15} />
          <span>
            In the exported PDF, <strong>Section 4A</strong> lists strictly investigator-confirmed contradictions and notes, while <strong>Section 4B</strong> separately labels AI-generated possible discrepancies and logged ForensicQuery answers.
          </span>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {/* Investigator Notes */}
      <div className="grid-2" style={{ gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1.4fr)', alignItems: 'start' }}>
        <form className="card" onSubmit={handleAddNote}>
          <div className="card-header">
            <h3 className="card-title"><NotebookPen size={16} /> Add Investigator Note</h3>
          </div>
          <div className="form-group">
            <label className="form-label">Note Title *</label>
            <input
              className="input"
              placeholder="e.g., Confirmed badge entry contradicts alibi"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              minLength={2}
            />
          </div>
          <div className="grid-2" style={{ gap: 10 }}>
            <div className="form-group">
              <label className="form-label">Category</label>
              <select
                className="select"
                value={category}
                onChange={(e) => setCategory(e.target.value as InvestigatorNoteItem['category'])}
              >
                <option value="FINDING">Confirmed Finding</option>
                <option value="OBSERVATION">Observation</option>
                <option value="ACTION_ITEM">Action Item</option>
                <option value="CHAIN_NOTE">Chain-of-Custody Note</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Author</label>
              <input className="input" value={author} onChange={(e) => setAuthor(e.target.value)} />
            </div>
          </div>
          <div className="form-group">
            <label className="form-label">Detailed Notes / Reference *</label>
            <textarea
              className="textarea"
              rows={4}
              placeholder="Document verified findings, subpoena requests, or evidence references..."
              value={content}
              onChange={(e) => setContent(e.target.value)}
              required
              minLength={2}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={saving} style={{ width: '100%' }}>
            <Plus size={14} /> {saving ? 'Saving Note...' : 'Save Note to Case & Report'}
          </button>
        </form>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title"><NotebookPen size={16} /> Saved Investigator Notes ({notes.length})</h3>
          </div>
          {loading ? (
            <div className="empty-state">Loading notes...</div>
          ) : notes.length === 0 ? (
            <div className="empty-state">
              <NotebookPen size={30} color="#94a3b8" />
              <h3>No investigator notes yet</h3>
              <p>Notes saved here are logged to the chain of custody and included inside Section 4A of the generated PDF report.</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {notes.map((n) => (
                <div key={n.id} className="citation-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6, gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                      <span className={NOTE_BADGE[n.category] ?? 'badge badge-neutral'}>{n.category.replace('_', ' ')}</span>
                      <strong style={{ color: 'var(--navy-900)', fontSize: 13.5 }}>{n.title}</strong>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      style={{ padding: '3px 7px', color: 'var(--danger-text)' }}
                      onClick={() => handleDeleteNote(n.id)}
                      title="Delete note"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                  <div style={{ fontSize: 13, color: 'var(--text-primary)', whiteSpace: 'pre-wrap' }}>{n.content}</div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>
                    Recorded by <strong>{n.author}</strong> · {formatDateTime(n.created_at)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
