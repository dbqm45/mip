import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { PageHeader, SideMark } from '../components/ui';
import { Icon } from '../components/icons';

export interface RepoDraft { name: string; provider_url: string; kind: string; default_branch: string }
export const emptyRepo = (): RepoDraft => ({ name: '', provider_url: '', kind: 'BACKEND', default_branch: '' });

export const SCOPES: [string, string][] = [
  ['BACKEND', 'Backend'],
  ['FRONTEND', 'Frontend'],
  ['API', 'API'],
  ['DATA', 'Data'],
  ['INTEGRATION', 'Integration'],
  ['TESTING', 'Testing'],
];

/**
 * The fields of one repository, each with its label above it. `paired` puts them two by two (New project);
 * without it the name and the address take the whole width (the panel of Apps & repositories).
 */
export function RepoFields({ repo, side, paired, onChange }: {
  repo: RepoDraft; side: 'B' | 'A'; paired?: boolean; onChange: (patch: Partial<RepoDraft>) => void;
}) {
  const name = (
    <label className="field"><span className="field-label">Repository</span>
      <input placeholder={side === 'B' ? 'customer-service' : 'account-service'} value={repo.name}
             onChange={(e) => onChange({ name: e.target.value })} required /></label>
  );
  const url = (
    <label className="field"><span className="field-label">URL or path</span>
      <input placeholder="https://github.com/org/repo.git" value={repo.provider_url}
             onChange={(e) => onChange({ provider_url: e.target.value })} required /></label>
  );
  const kind = (
    <label className="field"><span className="field-label">Kind</span>
      <select value={repo.kind} onChange={(e) => onChange({ kind: e.target.value })}>
        <option value="BACKEND">Backend</option>
        <option value="FRONTEND">Frontend</option>
        <option value="LIBRARY">Library</option>
        <option value="OTHER">Other</option>
      </select></label>
  );
  const branch = (
    <label className="field"><span className="field-label">Branch (optional)</span>
      <input placeholder="main" value={repo.default_branch} onChange={(e) => onChange({ default_branch: e.target.value })} /></label>
  );
  return paired
    ? <div className="form-grid">{name}{kind}{url}{branch}</div>
    : <>{name}{url}<div className="form-grid">{kind}{branch}</div></>;
}

function RepoEditor({ side, repos, onChange }: { side: 'B' | 'A'; repos: RepoDraft[]; onChange: (r: RepoDraft[]) => void }) {
  const set = (i: number, patch: Partial<RepoDraft>) => onChange(repos.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <div className="repo-editor">
      {repos.map((r, i) => (
        <div className={repos.length > 1 ? 'repo-line' : undefined} key={i}>
          {repos.length > 1 && (
            <div className="repo-line-head">
              <span className="small muted">Repository {i + 1}</span>
              <button type="button" className="btn ghost small" onClick={() => onChange(repos.filter((_, j) => j !== i))}>
                <Icon name="close" size={14} />Remove</button>
            </div>
          )}
          <RepoFields repo={r} side={side} paired onChange={(patch) => set(i, patch)} />
        </div>
      ))}
      <button type="button" className="btn small" onClick={() => onChange([...repos, emptyRepo()])}><Icon name="plus" size={16} />Add repository</button>
    </div>
  );
}

export function NewProjectPage() {
  const nav = useNavigate();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [bName, setBName] = useState('Application B');
  const [aName, setAName] = useState('Application A');
  const [bRepos, setBRepos] = useState<RepoDraft[]>([emptyRepo()]);
  const [aRepos, setARepos] = useState<RepoDraft[]>([emptyRepo()]);
  const [scope, setScope] = useState<string[]>(SCOPES.map((s) => s[0]));
  const [runNow, setRunNow] = useState(true);
  // Only a table of the views and processes, no code to read: the project has the old application and nothing else.
  const [fromTable, setFromTable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const p = await api.createProject({ name, description: description || undefined });
      const b = await api.createApplication(p.id, { name: bName, role: 'SOURCE' });
      if (fromTable) {
        nav(`/p/${p.id}/readiness/exit-plan`);
        return;
      }
      const a = await api.createApplication(p.id, { name: aName, role: 'TARGET' });
      for (const r of bRepos) await api.createRepository(b.id, { ...r, default_branch: r.default_branch || undefined });
      for (const r of aRepos) await api.createRepository(a.id, { ...r, default_branch: r.default_branch || undefined });
      if (runNow) await api.startAnalysis(p.id, { source_application_id: b.id, target_application_id: a.id, analysis_scope: scope });
      nav(`/p/${p.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="page form-page">
      <PageHeader
        title="New project"
        subtitle="Name the migration, then point MIP at the code of both applications."
        actions={<Link to="/" className="btn ghost">Back to projects</Link>}
      />
      <form onSubmit={submit} className="stack">
        <fieldset className="panel">
          <legend className="sr-only">The migration</legend>
          <h2 className="form-section-title">1 · The migration</h2>
          <label className="field"><span className="field-label">Name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} required placeholder="CRM consolidation B &#8594; A" />
          </label>
          <label className="field"><span className="field-label">Description (optional)</span>
            <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <label className="check"><input type="checkbox" checked={fromTable} onChange={(e) => setFromTable(e.target.checked)} />
            I have a table of the views and processes, and no code to analyse yet</label>
        </fieldset>

        <div className="form-section-head">
          <h2 className="form-section-title">2 · {fromTable ? 'The old application' : 'The two applications'}</h2>
          {!fromTable && <p className="small muted">MIP only reads the code. Do not put tokens in the URL: access to private repositories is set up on the server.</p>}
        </div>

        {fromTable && (
          <fieldset className="panel">
            <legend className="sr-only">Legacy application</legend>
            <h3 className="form-app-title"><SideMark side="B" />Legacy application</h3>
            <label className="field"><span className="field-label">Application name</span>
              <input value={bName} onChange={(e) => setBName(e.target.value)} required /></label>
            <p className="small muted">No repository is needed: the exit plan starts from the table you import next.</p>
          </fieldset>
        )}

        {!fromTable && <div className="two-sides">
          {([['B', 'Legacy application', bName, setBName, bRepos, setBRepos], ['A', 'Target application', aName, setAName, aRepos, setARepos]] as const)
            .map(([side, title, appName, setAppName, repos, setRepos]) => (
              <fieldset key={side} className="panel">
                <legend className="sr-only">{title}</legend>
                <h3 className="form-app-title"><SideMark side={side} />{title}</h3>
                <label className="field"><span className="field-label">Application name</span>
                  <input value={appName} onChange={(e) => setAppName(e.target.value)} required /></label>
                <RepoEditor side={side} repos={repos} onChange={setRepos} />
              </fieldset>
            ))}
        </div>}

        {!fromTable && <fieldset className="panel">
          <legend className="sr-only">What to analyse</legend>
          <h2 className="form-section-title">3 · What to analyse</h2>
          <div className="checks">
            {SCOPES.map(([k, l]) => (
              <label key={k} className="check">
                <input type="checkbox" checked={scope.includes(k)}
                       onChange={(e) => setScope(e.target.checked ? [...scope, k] : scope.filter((s) => s !== k))} />
                {l}
              </label>
            ))}
          </div>
          <div className="form-divider">
            <label className="check"><input type="checkbox" checked={runNow} onChange={(e) => setRunNow(e.target.checked)} />
              Run the analysis immediately after creation</label>
          </div>
        </fieldset>}
        {error && <div className="note error" role="alert">{error}</div>}
        <div className="row-wrap">
          <button className="btn primary" disabled={busy || (!fromTable && scope.length === 0)}>{busy ? 'Creating…' : 'Create project'}</button>
          <Link to="/" className="btn">Cancel</Link>
        </div>
      </form>
    </div>
  );
}
