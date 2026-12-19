import React, { useEffect, useMemo, useState } from 'react';
import {
  Network,
  AlertTriangle,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Sparkles,
  Search,
  Link2,
} from 'lucide-react';
import { api, formatDateTime } from '../api/client';
import type {
  ContradictionItem,
  ContradictionReviewStatus,
  CorrelationResponse,
  GraphEdge,
  GraphNode,
} from '../types';
import { SeverityBadge } from '../components/Badge';

interface Props {
  caseId: string;
}

const TYPE_COLORS: Record<string, { fill: string; stroke: string; label: string }> = {
  person: { fill: '#0f2557', stroke: '#0a1938', label: 'Person' },
  ip: { fill: '#b91c1c', stroke: '#7f1d1d', label: 'IP' },
  email: { fill: '#1d4ed8', stroke: '#1e3a8a', label: 'Email' },
  domain: { fill: '#047857', stroke: '#065f46', label: 'Domain' },
  device: { fill: '#b45309', stroke: '#78350f', label: 'Device' },
  file: { fill: '#4f46e5', stroke: '#312e81', label: 'File' },
};

const REVIEW_BADGE: Record<string, { cls: string; label: string }> = {
  CONFIRMED_CONTRADICTION: { cls: 'badge badge-danger', label: 'INVESTIGATOR-CONFIRMED' },
  POSSIBLE_DISCREPANCY: { cls: 'badge badge-warning', label: 'AI POSSIBLE DISCREPANCY' },
  DISMISSED: { cls: 'badge badge-neutral', label: 'DISMISSED' },
};

export function CorrelationPage({ caseId }: Props) {
  const [data, setData] = useState<CorrelationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [activeType, setActiveType] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [egoOnly, setEgoOnly] = useState<boolean>(false);

  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [contraFilter, setContraFilter] = useState<'ALL' | ContradictionReviewStatus>('ALL');

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getCorrelation(caseId);
      setData(res);
      setSelectedNode((prev) => (prev ? res.nodes.find((n) => n.id === prev.id) ?? res.nodes[0] ?? null : res.nodes[0] ?? null));
      setSelectedEdge(null);
      const notesMap: Record<string, string> = {};
      res.contradictions.forEach((c) => {
        if (c.reviewer_note) notesMap[c.id] = c.reviewer_note;
      });
      setReviewNotes((prev) => ({ ...notesMap, ...prev }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load correlation analysis');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [caseId]);

  const handleReview = async (c: ContradictionItem, status: ContradictionReviewStatus) => {
    setReviewingId(c.id);
    setError(null);
    try {
      await api.reviewContradiction(caseId, c.id, {
        review_status: status,
        reviewer_note: reviewNotes[c.id] ?? c.reviewer_note ?? '',
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save contradiction review');
    } finally {
      setReviewingId(null);
    }
  };

  const neighborIds = useMemo(() => {
    if (!data || !selectedNode) return new Set<string>();
    const s = new Set<string>([selectedNode.id]);
    data.edges.forEach((e) => {
      if (e.source === selectedNode.id) s.add(e.target);
      if (e.target === selectedNode.id) s.add(e.source);
    });
    return s;
  }, [data, selectedNode]);

  const connectedEntities = useMemo(() => {
    if (!data || !selectedNode) return [];
    const nodeMap = new Map(data.nodes.map((n) => [n.id, n]));
    const items: Array<{ node: GraphNode; edge: GraphEdge }> = [];
    data.edges.forEach((e) => {
      if (e.source === selectedNode.id && nodeMap.has(e.target)) {
        items.push({ node: nodeMap.get(e.target)!, edge: e });
      } else if (e.target === selectedNode.id && nodeMap.has(e.source)) {
        items.push({ node: nodeMap.get(e.source)!, edge: e });
      }
    });
    return items.sort((a, b) => b.edge.weight - a.edge.weight);
  }, [data, selectedNode]);

  const layout = useMemo(() => {
    if (!data) return { nodes: [], edges: [] };
    const q = searchTerm.trim().toLowerCase();
    let filteredNodes = activeType === 'all' ? data.nodes : data.nodes.filter((n) => n.type === activeType);
    if (q) {
      filteredNodes = filteredNodes.filter((n) => n.label.toLowerCase().includes(q) || n.id === selectedNode?.id);
    }
    if (egoOnly && selectedNode) {
      filteredNodes = filteredNodes.filter((n) => neighborIds.has(n.id));
    }
    const ids = new Set(filteredNodes.map((n) => n.id));
    const width = 760;
    const height = 460;
    const cx = width / 2;
    const cy = height / 2;

    const sorted = [...filteredNodes].sort((a, b) => b.weight - a.weight);
    const positioned = sorted.map((n, idx) => {
      if (sorted.length === 1) return { ...n, x: cx, y: cy };
      const innerCount = Math.min(10, Math.max(1, Math.floor(sorted.length / 3)));
      if (idx < innerCount) {
        const angle = (2 * Math.PI * idx) / innerCount - Math.PI / 2;
        return { ...n, x: cx + 125 * Math.cos(angle), y: cy + 92 * Math.sin(angle) };
      }
      const outerIdx = idx - innerCount;
      const outerTotal = sorted.length - innerCount;
      const angle = (2 * Math.PI * outerIdx) / outerTotal - Math.PI / 2 + 0.14;
      return { ...n, x: cx + 312 * Math.cos(angle), y: cy + 188 * Math.sin(angle) };
    });

    const posMap = new Map(positioned.map((n) => [n.id, n]));
    const edges = data.edges
      .filter((e) => ids.has(e.source) && ids.has(e.target))
      .map((e) => ({
        ...e,
        from: posMap.get(e.source)!,
        to: posMap.get(e.target)!,
      }))
      .filter((e) => e.from && e.to);

    return { nodes: positioned, edges };
  }, [data, activeType, searchTerm, egoOnly, selectedNode, neighborIds]);

  if (loading) return <div className="card empty-state">Building NetworkX evidence relationship graph...</div>;
  if (error && !data) return <div className="alert alert-danger">{error}</div>;
  if (!data) return null;

  const confirmedCount = data.contradictions.filter((c) => c.review_status === 'CONFIRMED_CONTRADICTION').length;
  const possibleCount = data.contradictions.filter((c) => c.review_status === 'POSSIBLE_DISCREPANCY').length;
  const visibleContras =
    contraFilter === 'ALL'
      ? data.contradictions
      : data.contradictions.filter((c) => (c.review_status ?? 'POSSIBLE_DISCREPANCY') === contraFilter);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* KPI strip */}
      <div className="grid-4">
        <div className="stat-card">
          <div>
            <div className="stat-label">Nodes Mapped</div>
            <div className="stat-value">{String(data.stats.total_entities ?? 0)}</div>
            <div className="stat-foot">Users, IPs, emails, devices &amp; files</div>
          </div>
          <div className="stat-icon"><Network size={19} /></div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Evidence Links</div>
            <div className="stat-value">{String(data.stats.displayed_edges ?? 0)}</div>
            <div className="stat-foot">Density {String(data.stats.graph_density ?? 0)} · source-linked</div>
          </div>
          <div className="stat-icon"><Link2 size={19} /></div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">AI Discrepancies</div>
            <div className="stat-value" style={{ color: possibleCount > 0 ? 'var(--warning-text)' : 'var(--navy-900)' }}>
              {possibleCount}
            </div>
            <div className="stat-foot">Awaiting investigator review</div>
          </div>
          <div className="stat-icon" style={{ background: 'var(--warning-bg)', color: 'var(--warning-text)' }}>
            <Sparkles size={19} />
          </div>
        </div>
        <div className="stat-card">
          <div>
            <div className="stat-label">Confirmed Conflicts</div>
            <div className="stat-value" style={{ color: confirmedCount > 0 ? 'var(--danger-text)' : 'var(--navy-900)' }}>
              {confirmedCount}
            </div>
            <div className="stat-foot">Verified by investigator</div>
          </div>
          <div className="stat-icon" style={{ background: confirmedCount > 0 ? 'var(--danger-bg)' : 'var(--navy-50)', color: confirmedCount > 0 ? 'var(--danger-text)' : 'var(--navy-900)' }}>
            <AlertTriangle size={19} />
          </div>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {/* Graph + Inspector */}
      <div className="grid-2" style={{ gridTemplateColumns: 'minmax(0, 2.15fr) minmax(290px, 1fr)', alignItems: 'start' }}>
        <div className="card">
          <div className="card-header" style={{ flexWrap: 'wrap' }}>
            <div>
              <h2 className="card-title"><Network size={16} /> Interactive Evidence Relationship Graph</h2>
              <p className="card-subtitle">Click any entity or file node to explore connections; click any link to inspect its exact source record.</p>
            </div>
            <button className="btn btn-secondary btn-sm" onClick={loadData} title="Refresh graph">
              <RefreshCw size={12} /> Refresh
            </button>
          </div>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: 12 }}>
            <div style={{ position: 'relative', flex: '1 1 180px', maxWidth: 230 }}>
              <Search size={13} color="#64748b" style={{ position: 'absolute', left: 9, top: 10 }} />
              <input
                className="input"
                style={{ paddingLeft: 28, paddingTop: 6, paddingBottom: 6, fontSize: 12.5 }}
                placeholder="Search entity or file..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <button className={`btn btn-sm ${activeType === 'all' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setActiveType('all')}>
              All ({data.nodes.length})
            </button>
            {Object.entries(TYPE_COLORS).map(([t, cfg]) => {
              const cnt = data.entity_summary[t] ?? 0;
              if (cnt === 0) return null;
              return (
                <button
                  key={t}
                  className={`btn btn-sm ${activeType === t ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => setActiveType(t)}
                  style={{ fontSize: 11 }}
                >
                  <span style={{ width: 8, height: 8, borderRadius: t === 'file' ? 2 : '50%', background: cfg.fill, display: 'inline-block' }} />
                  {cfg.label} ({cnt})
                </button>
              );
            })}
            <label style={{ fontSize: 11.5, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer', marginLeft: 'auto' }}>
              <input type="checkbox" checked={egoOnly} onChange={(e) => setEgoOnly(e.target.checked)} />
              Connected only
            </label>
          </div>

          {layout.nodes.length === 0 ? (
            <div className="empty-state">
              <Network size={32} color="#94a3b8" />
              <h3>No matching entities</h3>
              <p>Clear your filter/search or upload evidence files containing users, IPs, emails, domains, or devices.</p>
            </div>
          ) : (
            <div style={{ background: '#f8fafd', border: '1px solid var(--border)', borderRadius: 10, overflow: 'hidden' }}>
              <svg viewBox="0 0 760 460" width="100%" style={{ display: 'block', maxHeight: 470 }}>
                {layout.edges.map((e, i) => {
                  const isEdgeSelected =
                    selectedEdge &&
                    ((selectedEdge.source === e.source && selectedEdge.target === e.target) ||
                      (selectedEdge.source === e.target && selectedEdge.target === e.source));
                  const isHighlighted =
                    isEdgeSelected || (selectedNode && (e.source === selectedNode.id || e.target === selectedNode.id));
                  return (
                    <line
                      key={i}
                      x1={e.from.x}
                      y1={e.from.y}
                      x2={e.to.x}
                      y2={e.to.y}
                      stroke={isEdgeSelected ? '#b91c1c' : isHighlighted ? '#0f2557' : '#cbd5e1'}
                      strokeWidth={isEdgeSelected ? 3.5 : isHighlighted ? Math.min(2.8, 1.3 + e.weight * 0.3) : 0.9}
                      strokeOpacity={isEdgeSelected ? 1 : isHighlighted ? 0.8 : 0.25}
                      style={{ cursor: 'pointer' }}
                      onClick={() => setSelectedEdge(e)}
                    />
                  );
                })}
                {layout.nodes.map((n) => {
                  const c = TYPE_COLORS[n.type] ?? { fill: '#334155', stroke: '#0f172a', label: n.type };
                  const isSelected = selectedNode?.id === n.id;
                  const isNeighbor = selectedNode ? neighborIds.has(n.id) : true;
                  const r = Math.min(18, Math.max(8, 7.5 + Math.sqrt(n.weight) * 1.9));
                  return (
                    <g
                      key={n.id}
                      style={{ cursor: 'pointer', opacity: isNeighbor ? 1 : 0.25 }}
                      onClick={() => {
                        setSelectedNode(n);
                        setSelectedEdge(null);
                      }}
                    >
                      {isSelected && (
                        <circle cx={n.x} cy={n.y} r={r + 5} fill="none" stroke="#1e3a8a" strokeWidth={2.5} strokeDasharray="3 2" />
                      )}
                      {n.type === 'file' ? (
                        <rect
                          x={n.x - r}
                          y={n.y - r * 0.82}
                          width={r * 2}
                          height={r * 1.64}
                          rx={4}
                          fill={c.fill}
                          stroke={isSelected ? '#ffffff' : c.stroke}
                          strokeWidth={isSelected ? 2.5 : 1.5}
                        />
                      ) : (
                        <circle cx={n.x} cy={n.y} r={r} fill={c.fill} stroke={isSelected ? '#ffffff' : c.stroke} strokeWidth={isSelected ? 2.5 : 1.5} />
                      )}
                      <text
                        x={n.x}
                        y={n.y + r + 11}
                        textAnchor="middle"
                        fontSize={9.5}
                        fontWeight={isSelected ? 700 : 500}
                        fill="#0f172a"
                      >
                        {n.label.length > 20 ? `${n.label.slice(0, 18)}…` : n.label}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          )}
        </div>

        {/* Entity & Edge Inspector */}
        <div className="card" style={{ maxHeight: 580, overflowY: 'auto' }}>
          <div className="card-header">
            <h3 className="card-title">{selectedEdge ? 'Relationship Source' : 'Entity Inspector'}</h3>
            {selectedEdge && (
              <button className="btn btn-secondary btn-sm" onClick={() => setSelectedEdge(null)}>
                Back
              </button>
            )}
          </div>
          {selectedEdge ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="badge badge-navy mono" style={{ alignSelf: 'flex-start' }}>{selectedEdge.relation}</div>
              <div style={{ fontSize: 12.5 }}>
                <strong>From:</strong> <span className="mono">{selectedEdge.source}</span>
                <br />
                <strong>To:</strong> <span className="mono">{selectedEdge.target}</span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                Co-occurrence count: <strong>{selectedEdge.weight}</strong>
              </div>
              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--navy-900)' }}>
                Original Evidence Source(s):
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {(selectedEdge.evidence_sources && selectedEdge.evidence_sources.length > 0
                  ? selectedEdge.evidence_sources
                  : selectedEdge.evidence_files.map((f) => ({ evidence_id: f, source_filename: f, reference_label: 'Reference' }))
                ).map((ref, idx) => (
                  <div key={idx} className="citation-card" style={{ padding: '8px 10px' }}>
                    <div style={{ fontWeight: 700, fontSize: 12, color: 'var(--navy-900)' }}>{ref.source_filename}</div>
                    <span className="badge badge-info" style={{ marginTop: 4 }}>{ref.reference_label}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : selectedNode ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <span className="badge badge-navy" style={{ textTransform: 'uppercase' }}>{selectedNode.type}</span>
                <h3 style={{ margin: '6px 0 0', fontSize: 15.5, color: 'var(--navy-900)', wordBreak: 'break-all' }}>
                  {selectedNode.label}
                </h3>
              </div>
              <div className="grid-2" style={{ gap: 8 }}>
                <div style={{ background: 'var(--bg-subtle)', padding: 9, borderRadius: 8 }}>
                  <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>Mentions</div>
                  <div style={{ fontSize: 19, fontWeight: 700, color: 'var(--navy-900)' }}>{selectedNode.mentions}</div>
                </div>
                <div style={{ background: 'var(--bg-subtle)', padding: 9, borderRadius: 8 }}>
                  <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>Connections</div>
                  <div style={{ fontSize: 19, fontWeight: 700, color: 'var(--navy-900)' }}>{selectedNode.degree}</div>
                </div>
              </div>

              <div>
                <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--text-secondary)', marginBottom: 6 }}>
                  Connected Entities ({connectedEntities.length}) — click to explore:
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 5, maxHeight: 200, overflowY: 'auto' }}>
                  {connectedEntities.slice(0, 20).map(({ node, edge }) => (
                    <div
                      key={node.id}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: 6,
                        padding: '6px 8px',
                        borderRadius: 6,
                        background: 'var(--bg-subtle)',
                        border: '1px solid var(--border)',
                        fontSize: 11.5,
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => setSelectedNode(node)}
                        style={{ border: 'none', background: 'transparent', padding: 0, cursor: 'pointer', textAlign: 'left', color: 'var(--navy-900)', fontWeight: 600, fontFamily: 'inherit', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                      >
                        <span style={{ display: 'inline-block', width: 7, height: 7, borderRadius: '50%', background: TYPE_COLORS[node.type]?.fill ?? '#475569', marginRight: 5 }} />
                        {node.label}
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        style={{ padding: '2px 6px', fontSize: 10 }}
                        onClick={() => setSelectedEdge(edge)}
                        title="View source record linking these nodes"
                      >
                        src
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--text-secondary)', marginBottom: 5 }}>
                  Original Evidence Files ({selectedNode.evidence_files.length}):
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  {selectedNode.evidence_files.map((fn) => (
                    <div key={fn} className="mono" style={{ fontSize: 11, background: 'var(--navy-50)', padding: '4px 8px', borderRadius: 6, color: 'var(--navy-900)' }}>
                      {fn}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>Click a node in the graph to explore connected entities and sources.</div>
          )}
        </div>
      </div>

      {/* AI Contradiction Analyzer */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h3 className="card-title">
              <AlertTriangle size={16} color="#b91c1c" /> AI Contradiction Analyzer ({visibleContras.length})
            </h3>
            <p className="card-subtitle">
              Automated cross-source checks flag <strong>possible discrepancies</strong> (AI-generated). Investigators review citations and confirm contradictions before final reporting. Exact duplicates are excluded.
            </p>
          </div>
          <div className="tabs">
            {(['ALL', 'POSSIBLE_DISCREPANCY', 'CONFIRMED_CONTRADICTION', 'DISMISSED'] as const).map((st) => (
              <button
                key={st}
                className={`tab-btn ${contraFilter === st ? 'active' : ''}`}
                onClick={() => setContraFilter(st)}
                style={{ fontSize: 11.5 }}
              >
                {st === 'ALL'
                  ? `All (${data.contradictions.length})`
                  : st === 'POSSIBLE_DISCREPANCY'
                  ? `Possible (${possibleCount})`
                  : st === 'CONFIRMED_CONTRADICTION'
                  ? `Confirmed (${confirmedCount})`
                  : 'Dismissed'}
              </button>
            ))}
          </div>
        </div>

        {visibleContras.length === 0 ? (
          <div className="alert alert-success">No contradictions in this status filter.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {visibleContras.map((c) => {
              const revStatus = c.review_status ?? 'POSSIBLE_DISCREPANCY';
              const revCfg = REVIEW_BADGE[revStatus] ?? REVIEW_BADGE.POSSIBLE_DISCREPANCY;
              const isConfirmed = revStatus === 'CONFIRMED_CONTRADICTION';
              const isDismissed = revStatus === 'DISMISSED';
              return (
                <div
                  key={c.id}
                  style={{
                    border: `1px solid ${isConfirmed ? 'var(--danger-border)' : isDismissed ? 'var(--border)' : 'var(--warning-border)'}`,
                    borderLeft: `4px solid ${isConfirmed ? '#b91c1c' : isDismissed ? '#94a3b8' : '#d97706'}`,
                    borderRadius: 10,
                    padding: 15,
                    background: isConfirmed ? '#fffafa' : isDismissed ? '#f8fafc' : '#fffdf7',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
                    <span className={revCfg.cls}>{revCfg.label}</span>
                    <SeverityBadge severity={c.severity} />
                    <span className="badge badge-neutral mono">{c.category}</span>
                    <span className="badge badge-navy">Entity: {c.entity}</span>
                    <span className="mono" style={{ fontSize: 10.5, color: 'var(--text-muted)', marginLeft: 'auto' }}>
                      ID: {c.id}
                    </span>
                  </div>

                  <div style={{ fontSize: 13.8, fontWeight: 700, color: 'var(--text-primary)', marginBottom: 6 }}>
                    {c.summary}
                  </div>
                  {c.explanation && (
                    <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginBottom: 10, background: 'rgba(15,37,87,0.04)', padding: '8px 10px', borderRadius: 6 }}>
                      <strong>Why these records may conflict:</strong> {c.explanation}
                    </div>
                  )}

                  <div className="grid-2" style={{ gap: 10, marginBottom: 12 }}>
                    {[
                      { label: 'Citation A', ev: c.evidence_a },
                      { label: 'Citation B', ev: c.evidence_b },
                    ].map(({ label, ev }, idx) => (
                      <div key={idx} className="citation-card" style={{ background: '#ffffff' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4, gap: 6, flexWrap: 'wrap' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <span className="badge badge-navy">{label}</span>
                            <strong style={{ fontSize: 12, color: 'var(--navy-900)' }}>{String(ev.source_filename)}</strong>
                          </div>
                          <span className="badge badge-info">{String(ev.reference_label)}</span>
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>“{String(ev.excerpt)}”</div>
                        {Boolean(ev.sha256_prefix) && (
                          <div className="mono" style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
                            SHA-256: {String(ev.sha256_prefix)}…
                          </div>
                        )}
                      </div>
                    ))}
                  </div>

                  {/* Investigator Review Controls */}
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                    <input
                      className="input"
                      style={{ flex: '1 1 240px', fontSize: 12.5, padding: '6px 10px' }}
                      placeholder="Optional investigator review note..."
                      value={reviewNotes[c.id] ?? c.reviewer_note ?? ''}
                      onChange={(e) => setReviewNotes((prev) => ({ ...prev, [c.id]: e.target.value }))}
                    />
                    <button
                      className="btn btn-sm"
                      style={{ background: '#b91c1c', color: '#fff' }}
                      disabled={reviewingId === c.id}
                      onClick={() => handleReview(c, 'CONFIRMED_CONTRADICTION')}
                    >
                      <CheckCircle2 size={12} /> Confirm Contradiction
                    </button>
                    <button
                      className="btn btn-secondary btn-sm"
                      disabled={reviewingId === c.id}
                      onClick={() => handleReview(c, 'POSSIBLE_DISCREPANCY')}
                    >
                      Mark Possible
                    </button>
                    <button
                      className="btn btn-secondary btn-sm"
                      disabled={reviewingId === c.id}
                      onClick={() => handleReview(c, 'DISMISSED')}
                    >
                      <XCircle size={12} /> Dismiss
                    </button>
                  </div>
                  {c.reviewed_at && (
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>
                      Last reviewed by <strong>{c.reviewed_by || 'Investigator'}</strong> on {formatDateTime(c.reviewed_at)}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
