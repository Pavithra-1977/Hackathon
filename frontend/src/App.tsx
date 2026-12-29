import React, { useCallback, useEffect, useState } from 'react';
import {
  Shield,
  ShieldCheck,
  LayoutDashboard,
  Briefcase,
  FolderLock,
  Copy,
  Sparkles,
  Network,
  Clock,
  FileText,
} from 'lucide-react';
import { api } from './api/client';
import type { CaseItem } from './types';
import { CasesPage } from './pages/CasesPage';
import { DashboardPage } from './pages/DashboardPage';
import { EvidenceVaultPage } from './pages/EvidenceVaultPage';
import { IntegrityMonitorPage } from './pages/IntegrityMonitorPage';
import { DuplicatesPage } from './pages/DuplicatesPage';
import { ForensicQueryPage } from './pages/ForensicQueryPage';
import { CorrelationPage } from './pages/CorrelationPage';
import { TimelinePage } from './pages/TimelinePage';
import { ReportsPage } from './pages/ReportsPage';

type TabKey =
  | 'dashboard'
  | 'cases'
  | 'evidence'
  | 'integrity'
  | 'duplicates'
  | 'query'
  | 'correlation'
  | 'timeline'
  | 'reports';

const NAV_META: Record<TabKey, { title: string; subtitle: string }> = {
  dashboard: { title: 'Investigation Dashboard', subtitle: 'Overview of preserved evidence, integrity, duplicates, entities, and audit trail' },
  cases: { title: 'Cases', subtitle: 'Create and manage isolated forensic investigation workspaces' },
  evidence: { title: 'Evidence Vault', subtitle: 'Immutable upload, SHA-256 preservation, parsing & integrity verification' },
  integrity: { title: 'Evidence Integrity Monitor', subtitle: 'Batch SHA-256 checks, tamper detection & verification history log' },
  duplicates: { title: 'Duplicate Detection (FOR05)', subtitle: 'Exact SHA-256 duplicates and perceptual-hash near-duplicate images' },
  query: { title: 'ForensicQuery AI (FOR06)', subtitle: 'Ask questions across evidence with verified source citations' },
  correlation: { title: 'Graph & Contradiction Analyzer', subtitle: 'Interactive entity/file relationships and AI discrepancy review' },
  timeline: { title: 'Advanced Investigation Timeline', subtitle: 'UTC-normalized timestamps preserving original values & timezones' },
  reports: { title: 'Reports & Investigator Notes', subtitle: 'Generate structured PDF reports distinguishing confirmed vs AI observations' },
};

export default function App() {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [activeCaseId, setActiveCaseId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('dashboard');
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [temporaryStorage, setTemporaryStorage] = useState(false);
  const [loadingCases, setLoadingCases] = useState(true);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadCases = useCallback(async (selectId?: string) => {
    try {
      const list = await api.listCases();
      setCases(list);
      setActiveCaseId((prev) => {
        if (selectId && list.some((c) => c.id === selectId)) return selectId;
        if (prev && list.some((c) => c.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
      if (list.length === 0) setActiveTab('cases');
    } catch {
      // handled via apiOnline status
    } finally {
      setLoadingCases(false);
    }
  }, []);

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setApiOnline(true);
        setTemporaryStorage(h.storage === 'temporary');
      })
      .catch(() => setApiOnline(false));
    loadCases();
  }, [loadCases]);

  const activeCase = cases.find((c) => c.id === activeCaseId) ?? null;

  const handleDataChanged = async () => {
    await loadCases(activeCaseId ?? undefined);
    setRefreshTick((t) => t + 1);
  };

  const navItems: Array<{ key: TabKey; label: string; icon: React.ReactNode; badge?: number; needsCase?: boolean }> = [
    { key: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={16} />, needsCase: true },
    { key: 'cases', label: 'Cases', icon: <Briefcase size={16} />, badge: cases.length || undefined },
    { key: 'evidence', label: 'Evidence Vault', icon: <FolderLock size={16} />, badge: activeCase?.evidence_count || undefined, needsCase: true },
    { key: 'integrity', label: 'Integrity Monitor', icon: <ShieldCheck size={16} />, needsCase: true },
    { key: 'duplicates', label: 'Duplicates (FOR05)', icon: <Copy size={16} />, badge: activeCase?.duplicate_count || undefined, needsCase: true },
    { key: 'query', label: 'ForensicQuery (FOR06)', icon: <Sparkles size={16} />, needsCase: true },
    { key: 'correlation', label: 'Graph & Conflicts', icon: <Network size={16} />, needsCase: true },
    { key: 'timeline', label: 'Timeline', icon: <Clock size={16} />, needsCase: true },
    { key: 'reports', label: 'Reports & Notes', icon: <FileText size={16} />, needsCase: true },
  ];

  const meta = NAV_META[activeTab];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Shield size={20} strokeWidth={2.2} />
          </div>
          <div>
            <div className="brand-title">FORENSIQ</div>
            <div className="brand-subtitle">Evidence Intelligence</div>
          </div>
        </div>

        <div className="case-switcher">
          <label className="case-switcher-label">Active Case</label>
          <select
            className="case-select"
            value={activeCaseId ?? ''}
            onChange={(e) => setActiveCaseId(e.target.value || null)}
            disabled={cases.length === 0}
          >
            {cases.length === 0 ? (
              <option value="">No cases created</option>
            ) : (
              cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.case_number} — {c.title}
                </option>
              ))
            )}
          </select>
        </div>

        <nav className="nav-section">
          <div className="nav-group-label">Workspace</div>
          {navItems.slice(0, 2).map((item) => (
            <button
              key={item.key}
              className={`nav-item ${activeTab === item.key ? 'active' : ''}`}
              onClick={() => setActiveTab(item.key)}
              disabled={item.needsCase && !activeCaseId}
            >
              {item.icon}
              <span>{item.label}</span>
              {item.badge !== undefined && <span className="nav-badge">{item.badge}</span>}
            </button>
          ))}

          <div className="nav-group-label">Investigation</div>
          {navItems.slice(2).map((item) => (
            <button
              key={item.key}
              className={`nav-item ${activeTab === item.key ? 'active' : ''}`}
              onClick={() => setActiveTab(item.key)}
              disabled={item.needsCase && !activeCaseId}
              style={item.needsCase && !activeCaseId ? { opacity: 0.45, cursor: 'not-allowed' } : undefined}
            >
              {item.icon}
              <span>{item.label}</span>
              {item.badge !== undefined && <span className="nav-badge">{item.badge}</span>}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>
            <span className="status-dot" style={{ background: apiOnline === false ? '#f87171' : '#34d399' }} />
            Backend API: {apiOnline === null ? 'Checking…' : apiOnline ? 'Connected' : 'Offline'}
          </div>
          <div style={{ marginTop: 4, color: '#7ea0de' }}>FOR06 + FOR05 · v1.1.0</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <h1>{meta.title}</h1>
            <p>{meta.subtitle}</p>
          </div>
          <div className="topbar-actions">
            {activeCase && (
              <span className="badge badge-navy mono" style={{ padding: '5px 10px', fontSize: 11.5 }}>
                {activeCase.case_number} · {activeCase.evidence_count} file(s)
              </span>
            )}
          </div>
        </header>

        <main className="page-content">
          {apiOnline === false && (
            <div className="alert alert-danger" style={{ marginBottom: 18 }}>
              Cannot reach the FORENSIQ FastAPI backend at <span className="mono">/api</span>. Make sure the backend server is running on port 8000.
            </div>
          )}
          {temporaryStorage && (
            <div className="alert alert-info" style={{ marginBottom: 18 }}>
              Online demo with synthetic evidence. Explore the sample case freely. New cases and uploads are visible to other visitors and may disappear at any time, so please do not upload real evidence.
            </div>
          )}

          {loadingCases ? (
            <div className="card empty-state">Loading FORENSIQ workspace...</div>
          ) : activeTab === 'cases' || !activeCaseId ? (
            <CasesPage
              cases={cases}
              activeCaseId={activeCaseId}
              onSelectCase={(id) => setActiveCaseId(id)}
              onCasesChanged={loadCases}
              onNavigate={(tab) => setActiveTab(tab as TabKey)}
            />
          ) : activeTab === 'dashboard' ? (
            <DashboardPage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} onNavigate={(t) => setActiveTab(t as TabKey)} />
          ) : activeTab === 'evidence' ? (
            <EvidenceVaultPage key={activeCaseId} caseId={activeCaseId} onDataChanged={handleDataChanged} />
          ) : activeTab === 'integrity' ? (
            <IntegrityMonitorPage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} onDataChanged={handleDataChanged} />
          ) : activeTab === 'duplicates' ? (
            <DuplicatesPage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} />
          ) : activeTab === 'query' ? (
            <ForensicQueryPage key={activeCaseId} caseId={activeCaseId} />
          ) : activeTab === 'correlation' ? (
            <CorrelationPage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} />
          ) : activeTab === 'timeline' ? (
            <TimelinePage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} cases={cases} />
          ) : (
            <ReportsPage key={`${activeCaseId}-${refreshTick}`} caseId={activeCaseId} />
          )}
        </main>
      </div>
    </div>
  );
}
