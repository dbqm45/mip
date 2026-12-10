import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { CardTitle, PageHeader, SideMark } from '../components/ui';
import { Icon } from '../components/icons';

export interface RepoDraft { name: string; provider_url: string; kind: string; default_branch: string }
export const emptyRepo = (): RepoDraft => ({ name: '', provider_url: '', kind: 'BACKEND', default_branch: '' });

export const SCOPES: [string, string][] = [
  ['BACKEND', 'Backend and logic'],
  ['API', 'API contracts'],
  ['FRONTEND', 'Frontend and UI flows'],
  ['DATA', 'Data model'],
  ['INTEGRATION', 'Integrations, queues, jobs'],
  ['TESTING', 'Tests'],
];

/** The fields of one repository, each with its label above it. Also used on Applications & repositories. */
export function RepoFields({ repo, side, onChange }: { repo: RepoDraft; side: 'B' | 'A'; onChange: (patch: Partial<RepoDraft>) => void }) {
  return (
    <>
      <label className="field"><span>Repository</span>
        <input placeholder={side === 'B' ? 'customer-service' : 'account-service'} value={repo.name}
               onChange={(e) => onChange({ name: e.target.value })} required /></label>
      <label className="field"><span>URL or path</span>
        <input placeholder="https://github.com/org/repo.git" value={repo.provider_url}
               onChange={(e) => onChange({ provider_url: e.target.value })} required /></label>
      <label className="field"><span>Kind</span>
        <select value={repo.kind} onChange={(e) => onChange({ kind: e.target.value })}>
          <option value="BACKEND">Backend</option>
          <option value="FRONTEND">Frontend</option>
          <option value="LIBRARY">Library</option>
          <option value="OTHER">Other</option>
        </select></label>
      <label className="field"><span>Branch (optional)</span>
        <input placeholder="main" value={repo.default_branch} onChange={(e) => onChange({ default_branch: e.target.value })} /></label>
    </>
  );
}

function RepoEditor({ side, repos, onChange }: { side: 'B' | 'A'; repos: RepoDraft[]; onChange: (r: RepoDraft[]) => void }) {
  const set = (i: number, patch: Partial<RepoDraft>) => onChange(repos.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <div className="repo-editor">
      {repos.map((r, i) => (
        <div className="repo-line" key={i}>
          <RepoFields repo={r} side={side} onChange={(patch) => set(i, patch)} />
          <button type="button" className="btn ghost icon" aria-label="Remove repository"
                  onClick={() => onChange(repos.filter((_, j) => j !== i))} disabled={repos.length === 1}><Icon name="close" size={16} /></button>
        </div>
      ))}
      <button type="button" className="btn ghost small" onClick={() => onChange([...repos, emptyRepo()])}><Icon name="plus" size={16} />Add repository</button>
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
    <div className="page-solo">
      <PageHeader
        back={{ to: '/', label: 'Projects' }}
        title="New project"
        subtitle="Connect the repositories of the source (B) and target (A) applications. Repositories are read in read-only mode only; do not put tokens in the URL — access to private repositories is configured on the server side."
      />
      <form onSubmit={submit} className="stack">
        <fieldset className="frame">
          <legend className="sr-only">Project</legend>
          <CardTitle title="Project" />
          <div className="inner form-grid">
            <label className="field"><span>Name</span>
              <input value={name} onChange={(e) => setName(e.target.value)} required placeholder="CRM consolidation B &#8594; A" />
            </label>
            <label className="field"><span>Description (optional)</span>
              <input value={description} onChange={(e) => setDescription(e.target.value)} />
            </label>
            <label className="check"><input type="checkbox" checked={fromTable} onChange={(e) => setFromTable(e.target.checked)} />
              I have a table of the views and processes, and no code to analyse yet</label>
          </div>
        </fieldset>

        {fromTable && (
          <fieldset className="frame">
            <legend className="sr-only">source</legend>
            <CardTitle title={<><SideMark side="B" /> The old application</>} hint="source" />
            <div className="inner stack">
              <label className="field"><span>Application name</span>
                <input value={bName} onChange={(e) => setBName(e.target.value)} required /></label>
              <p className="small muted">No repository is needed: the exit plan starts from the table you import next.</p>
            </div>
          </fieldset>
        )}

        {!fromTable && <div className="two-sides">
          {([['B', 'source', bName, setBName, bRepos, setBRepos], ['A', 'target', aName, setAName, aRepos, setARepos]] as const)
            .map(([side, title, appName, setAppName, repos, setRepos]) => (
              <fieldset key={side} className="frame">
                <legend className="sr-only">{title}</legend>
                <CardTitle title={<><SideMark side={side} /> Application {side}</>} hint={title} />
                <div className="inner stack">
                  <label className="field"><span>Application name</span>
                    <input value={appName} onChange={(e) => setAppName(e.target.value)} required /></label>
                  <RepoEditor side={side} repos={repos} onChange={setRepos} />
                </div>
              </fieldset>
            ))}
        </div>}

        {!fromTable && <fieldset className="frame">
          <legend className="sr-only">Analysis scope</legend>
          <CardTitle title="Analysis scope" />
          <div className="inner stack">
          <div className="checks">
            {SCOPES.map(([k, l]) => (
              <label key={k} className="check">
                <input type="checkbox" checked={scope.includes(k)}
                       onChange={(e) => setScope(e.target.checked ? [...scope, k] : scope.filter((s) => s !== k))} />
                {l}
              </label>
            ))}
          </div>
          <label className="check"><input type="checkbox" checked={runNow} onChange={(e) => setRunNow(e.target.checked)} />
            Run the analysis immediately after creation</label>
          </div>
        </fieldset>}
        {error && <div className="note error" role="alert">{error}</div>}
        <div className="row-end">
          <Link to="/" className="btn">Cancel</Link>
          <button className="btn primary" disabled={busy || (!fromTable && scope.length === 0)}>{busy ? 'Creating…' : 'Create project'}</button>
        </div>
      </form>
    </div>
  );
}
