import { FormEvent, useState } from 'react';
import { api, Application, Role } from '../api';
import { useAsync } from '../hooks';
import { ErrorNote, RunPill, SideMark, Tag } from '../components/ui';
import { fmtDate, RUN_STATUS_LABEL, shortSha } from '../labels';
import { useProject } from './ProjectLayout';
import { RunAnalysisButton } from './Overview';

export function SetupPage() {
  const { projectId, source, target, refresh } = useProject();
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Aplikacje i repozytoria</h1>
          <p className="muted">Repozytoria są skanowane w trybie read-only. Każdy skan tworzy niezmienny snapshot konkretnego commita.</p>
        </div>
        <RunAnalysisButton />
      </header>
      <div className="two-sides">
        {(['SOURCE', 'TARGET'] as Role[]).map((role) => {
          const app = role === 'SOURCE' ? source : target;
          return app
            ? <AppPanel key={role} app={app} />
            : <CreateApp key={role} projectId={projectId} role={role} onDone={refresh} />;
        })}
      </div>
    </div>
  );
}

function CreateApp({ projectId, role, onDone }: { projectId: string; role: Role; onDone: () => void }) {
  const [name, setName] = useState('');
  const [error, setError] = useState<string>();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.createApplication(projectId, { name, role }); onDone(); } catch (err) { setError((err as Error).message); }
  };
  return (
    <form className={`frame side-panel side-panel-${role === 'SOURCE' ? 'B' : 'A'}`} onSubmit={submit}>
      <h2><SideMark side={role === 'SOURCE' ? 'B' : 'A'} /> {role === 'SOURCE' ? 'Aplikacja źródłowa' : 'Aplikacja docelowa'}</h2>
      <label className="field"><span>Nazwa</span><input required value={name} onChange={(e) => setName(e.target.value)} /></label>
      {error && <div className="note error">{error}</div>}
      <button className="btn primary">Dodaj aplikację</button>
    </form>
  );
}

function AppPanel({ app }: { app: Application }) {
  const side = app.role === 'SOURCE' ? 'B' : 'A';
  const repos = useAsync(() => api.repositories(app.id), [app.id], 4000);
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [kind, setKind] = useState('BACKEND');
  const [branch, setBranch] = useState('');
  const [error, setError] = useState<string>();

  const add = async (e: FormEvent) => {
    e.preventDefault();
    setError(undefined);
    try {
      await api.createRepository(app.id, { name, provider_url: url, kind, default_branch: branch || undefined });
      setName(''); setUrl(''); setBranch('');
      repos.reload();
    } catch (err) { setError((err as Error).message); }
  };
  const act = async (fn: () => Promise<unknown>) => {
    try { await fn(); repos.reload(); } catch (err) { setError((err as Error).message); }
  };

  return (
    <section className={`frame side-panel side-panel-${side}`}>
      <h2><SideMark side={side} /> {app.name}</h2>
      <p className="small muted">{app.role === 'SOURCE' ? 'Źródło migracji' : 'System docelowy'}</p>
      <ErrorNote error={repos.error} />
      <ul className="repo-list">
        {repos.data?.map((r) => {
          const s = r.latest_snapshot;
          const busy = s && (s.status === 'QUEUED' || s.status === 'RUNNING');
          return (
            <li key={r.id}>
              <div className="row-between">
                <div>
                  <strong>{r.name}</strong> <Tag>{r.kind}</Tag>
                  <div className="mono small muted">{r.provider_url}{r.default_branch ? ` @ ${r.default_branch}` : ''}</div>
                </div>
                <div className="row-wrap">
                  <button className="btn ghost small" disabled={!!busy} onClick={() => act(() => api.scan(r.id))}>
                    {busy ? 'Skanowanie…' : 'Skanuj'}
                  </button>
                  <button className="btn ghost small" aria-label={`Usuń ${r.name}`}
                          onClick={() => confirm(`Usunąć repozytorium ${r.name} z projektu?`) && act(() => api.deleteRepository(r.id))}>Usuń</button>
                </div>
              </div>
              {s ? (
                <div className="snap small">
                  <RunPill status={s.status} label={RUN_STATUS_LABEL[s.status]} />
                  {s.commit_sha && <span>commit <code>{shortSha(s.commit_sha)}</code></span>}
                  {s.status === 'COMPLETED' && (
                    <span className="muted">
                      {s.stats.endpoints} endpointów · {s.stats.routes} widoków · {s.stats.entities} encji ·{' '}
                      {s.stats.integrations} integracji · {s.stats.tests} testów
                    </span>
                  )}
                  <span className="muted">{fmtDate(s.scanned_at ?? s.created_at)}</span>
                  {s.services.length > 0 && <span>serwisy: {s.services.map((x) => `${x.name}${x.framework ? ` (${x.framework})` : ''}`).join(', ')}</span>}
                  {s.error && <span className="note error inline">{s.error}</span>}
                </div>
              ) : <div className="snap small muted">Nie skanowano — zostanie zeskanowane przy analizie.</div>}
            </li>
          );
        })}
      </ul>
      <form className="repo-add" onSubmit={add}>
        <h3>Dodaj repozytorium</h3>
        <input required placeholder="nazwa" value={name} onChange={(e) => setName(e.target.value)} aria-label="Nazwa" />
        <input required placeholder="URL git lub ścieżka lokalna" value={url} onChange={(e) => setUrl(e.target.value)} aria-label="URL" />
        <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Rodzaj">
          <option value="BACKEND">Backend</option><option value="FRONTEND">Frontend</option>
          <option value="LIBRARY">Biblioteka</option><option value="OTHER">Inne</option>
        </select>
        <input placeholder="branch" value={branch} onChange={(e) => setBranch(e.target.value)} aria-label="Branch" />
        <button className="btn primary">Dodaj</button>
        {error && <div className="note error">{error}</div>}
      </form>
    </section>
  );
}
