import React, { useEffect, useState } from 'react';
import { Clock, Filter, RotateCcw, Globe } from 'lucide-react';
import { api } from '../api/client';
import type { CaseItem, TimelineResponse } from '../types';
import { FileTypeBadge } from '../components/Badge';

interface Props {
  caseId: string;
  cases?: CaseItem[];
}

const CATEGORY_STYLE: Record<string, string> = {
  EXFILTRATION: 'badge badge-danger',
  SECURITY_ALERT: 'badge badge-danger',
  DEVICE_ACTIVITY: 'badge badge-warning',
  WITNESS_STATEMENT: 'badge badge-info',
  AUTHENTICATION: 'badge badge-navy',
  PHYSICAL_ACCESS: 'badge badge-success',
  COMMUNICATION: 'badge badge-info',
  GENERAL: 'badge badge-neutral',
};

const ALL_CATEGORIES = [
  'ALL',
  'EXFILTRATION',
  'DEVICE_ACTIVITY',
  'PHYSICAL_ACCESS',
  'AUTHENTICATION',
  'SECURITY_ALERT',
  'WITNESS_STATEMENT',
  'COMMUNICATION',
  'GENERAL',
];

export function TimelinePage({ caseId, cases = [] }: Props) {
  const [selectedCase, setSelectedCase] = useState<string>(caseId);
  const [sourceFilter, setSourceFilter] = useState<string>('');
  const [category, setCategory] = useState<string>('ALL');
  const [startTime, setStartTime] = useState<string>('');
  const [endTime, setEndTime] = useState<string>('');
  const [includeDateOnly, setIncludeDateOnly] = useState<boolean>(true);

  const [data, setData] = useState<TimelineResponse | null>(null);
  const [allSources, setAllSources] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedCase(caseId);
  }, [caseId]);

  const loadTimeline = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTimeline(selectedCase === 'ALL' ? 'ALL' : selectedCase, {
        source_filename: sourceFilter || undefined,
        category,
        start_time: startTime || undefined,
        end_time: endTime || undefined,
        include_date_only: includeDateOnly,
      });
      setData(res);
      if (res.available_sources && res.available_sources.length > 0) {
        setAllSources(res.available_sources);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load timeline');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTimeline();
  }, [selectedCase, sourceFilter, category, startTime, endTime, includeDateOnly]);

  const clearFilters = () => {
    setSelectedCase(caseId);
    setSourceFilter('');
    setCategory('ALL');
    setStartTime('');
    setEndTime('');
    setIncludeDateOnly(true);
  };

  const events = data?.events ?? [];
  const grouped: Array<{ date: string; events: typeof events }> = [];
  for (const ev of events) {
    const last = grouped[grouped.length - 1];
    if (last && last.date === ev.date_label) {
      last.events.push(ev);
    } else {
      grouped.push({ date: ev.date_label, events: [ev] });
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Advanced Filter Toolbar */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h2 className="card-title"><Clock size={16} /> Advanced Investigation Timeline ({events.length} events)</h2>
            <p className="card-subtitle">
              All timestamps normalized to UTC while preserving exact original values and timezone metadata. Duplicate files are excluded.
            </p>
          </div>
          <button className="btn btn-secondary btn-sm" onClick={clearFilters}>
            <RotateCcw size={12} /> Clear Filters
          </button>
        </div>

        <div className="grid-4" style={{ gap: 10, marginBottom: 12 }}>
          <div>
            <label className="form-label">Case Scope</label>
            <select className="select" value={selectedCase} onChange={(e) => setSelectedCase(e.target.value)}>
              <option value={caseId}>Active Case</option>
              {cases.length > 1 && <option value="ALL">All Cases (Cross-Case)</option>}
              {cases
                .filter((c) => c.id !== caseId)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.case_number} — {c.title}
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label className="form-label">Evidence Source</label>
            <select className="select" value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
              <option value="">All evidence sources</option>
              {allSources.map((src) => (
                <option key={src} value={src}>
                  {src}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="form-label">From (UTC date/time)</label>
            <input
              type="datetime-local"
              className="input"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
            />
          </div>
          <div>
            <label className="form-label">To (UTC date/time)</label>
            <input
              type="datetime-local"
              className="input"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
            />
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
            <Filter size={13} color="#64748b" />
            {ALL_CATEGORIES.map((cat) => (
              <button
                key={cat}
                className={`btn btn-sm ${category === cat ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setCategory(cat)}
                style={{ fontSize: 10.5, padding: '3px 8px' }}
              >
                {cat.replace('_', ' ')}
              </button>
            ))}
          </div>
          <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={includeDateOnly}
              onChange={(e) => setIncludeDateOnly(e.target.checked)}
            />
            Include date-only mentions
          </label>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {/* Timeline Events */}
      <div className="card">
        {loading ? (
          <div className="empty-state">Constructing normalized UTC timeline...</div>
        ) : events.length === 0 ? (
          <div className="empty-state">
            <Clock size={34} color="#94a3b8" />
            <h3>No events match the active filters</h3>
            <p>Adjust your case, source file, category, or time range filters to view more forensic events.</p>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
            {grouped.map((g) => (
              <div key={g.date}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                  <span className="badge badge-navy mono" style={{ fontSize: 12, padding: '4px 10px' }}>
                    {g.date} (UTC)
                  </span>
                  <div style={{ flex: 1, height: 1, background: 'var(--border)' }} />
                  <span style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{g.events.length} event(s)</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingLeft: 18, borderLeft: '2px solid #cbd5e1', marginLeft: 14 }}>
                  {g.events.map((ev) => (
                    <div
                      key={ev.id}
                      style={{
                        position: 'relative',
                        background: '#ffffff',
                        border: '1px solid var(--border)',
                        borderRadius: 10,
                        padding: '12px 15px',
                        boxShadow: 'var(--shadow-sm)',
                      }}
                    >
                      <span
                        style={{
                          position: 'absolute',
                          left: -25,
                          top: 18,
                          width: 12,
                          height: 12,
                          borderRadius: '50%',
                          background: 'var(--navy-900)',
                          border: '2px solid #ffffff',
                          boxShadow: '0 0 0 2px #cbd5e1',
                        }}
                      />
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                          <span className="mono" style={{ fontSize: 12.5, fontWeight: 700, color: 'var(--navy-900)' }}>
                            {ev.display_time}
                          </span>
                          <span className={CATEGORY_STYLE[ev.category] ?? 'badge badge-neutral'}>
                            {ev.category.replace('_', ' ')}
                          </span>
                          {selectedCase === 'ALL' && ev.case_number && (
                            <span className="badge badge-navy mono">{ev.case_number}</span>
                          )}
                          <FileTypeBadge fileType={ev.file_type} />
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
                          <strong style={{ color: 'var(--navy-900)' }}>{ev.source_filename}</strong>
                          <span className="badge badge-info">{ev.reference_label}</span>
                        </div>
                      </div>

                      {/* Original vs Normalized Timezone strip */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 6, fontSize: 11.2 }}>
                        <span className="mono" style={{ color: 'var(--text-secondary)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <Globe size={11} /> Normalized: <strong>{ev.normalized_utc || ev.timestamp}</strong>
                        </span>
                        {ev.original_timestamp && (
                          <span className="mono" style={{ color: 'var(--text-muted)' }}>
                            Original: “{ev.original_timestamp}”
                          </span>
                        )}
                        <span className={`badge ${ev.timezone_assumed ? 'badge-warning' : 'badge-success'}`} style={{ fontSize: 10 }}>
                          {ev.original_timezone || 'UTC (assumed)'}
                        </span>
                      </div>

                      <div style={{ fontSize: 13, color: 'var(--text-primary)', lineHeight: 1.55 }}>{ev.summary}</div>
                      {ev.entities.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 8 }}>
                          {ev.entities.map((ent) => (
                            <span key={ent} className="badge badge-neutral mono" style={{ fontSize: 10.5 }}>
                              {ent}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
