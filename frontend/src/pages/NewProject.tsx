import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { SideMark } from '../components/ui';

interface RepoDraft { name: string; provider_url: string; kind: string; default_branch: string }
const emptyRepo = (): RepoDraft => ({ name: '', provider_url: '', kind: 'BACKEND', default_branch: '' });

export const SCOPES: [string, string][] = [
  ['BACKEND', 'Backend i logika'],
  ['API', 'Kontrakty API'],
  ['FRONTEND', 'Frontend i przepływy UI'],
  ['DATA', 'Model danych'],
  ['INTEGRATION', 'Integracje, kolejki, joby'],
  ['TESTING', 'Testy'],
];

function RepoEditor({ side, repos, onChange }: { side: 'B' | 'A'; repos: RepoDraft[]; onChange: (r: RepoDraft[]) => void }) {
  const set = (i: number, patch: Partial<RepoDraft>) => onChange(repos.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <div className="repo-editor">
      {repos.map((r, i) => (
        <div className="repo-line" key={i}>
          <input aria-label="Nazwa repozytorium" placeholder={side === 'B' ? 'customer-service' : 'account-service'}
                 value={r.name} onChange={(e) => set(i, { name: e.target.value })} required />
          <input aria-label="URL lub ścieżka" placeholder="https://github.com/org/repo.git lub ścieżka lokalna"
                 value={r.provider_url} onChange={(e) => set(i, { provider_url: e.target.value })} required />
          <select aria-label="Rodzaj" value={r.kind} onChange={(e) => set(i, { kind: e.target.value })}>
            <option value="BACKEND">Backend</option>
            <option value="FRONTEND">Frontend</option>
            <option value="LIBRARY">Biblioteka</option>
            <option value="OTHER">Inne</option>
          </select>
          <input aria-label="Branch" placeholder="branch (opcjonalnie)" value={r.default_branch}
                 onChange={(e) => set(i, { default_branch: e.target.value })} />
          <button type="button" className="btn ghost icon" aria-label="Usuń repozytorium"
                  onClick={() => onChange(repos.filter((_, j) => j !== i))} disabled={repos.length === 1}>✕</button>
        </div>
      ))}
      <button type="button" className="btn ghost" onClick={() => onChange([...repos, emptyRepo()])}>Dodaj repozytorium</button>
    </div>
  );
}

export function NewProjectPage() {
  const nav = useNavigate();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [bName, setBName] = useState('Aplikacja B');
  const [aName, setAName] = useState('Aplikacja A');
  const [bRepos, setBRepos] = useState<RepoDraft[]>([emptyRepo()]);
  const [aRepos, setARepos] = useState<RepoDraft[]>([emptyRepo()]);
  const [scope, setScope] = useState<string[]>(SCOPES.map((s) => s[0]));
  const [runNow, setRunNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const p = await api.createProject({ name, description: description || undefined });
      const b = await api.createApplication(p.id, { name: bName, role: 'SOURCE' });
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
      <Link to="/" className="back">Projekty</Link>
      <h1>Nowy projekt migracyjny</h1>
      <p className="lead">Podłącz repozytoria aplikacji źródłowej (B) i docelowej (A). Repozytoria są czytane wyłącznie w trybie
        read-only; nie wpisuj tokenów w adresie — dostęp do prywatnych repozytoriów konfiguruje się po stronie serwera.</p>
      <form onSubmit={submit} className="stack">
        <fieldset className="panel">
          <legend>Projekt</legend>
          <label className="field"><span>Nazwa</span>
            <input value={name} onChange={(e) => setName(e.target.value)} required placeholder="Konsolidacja CRM B → A" />
          </label>
          <label className="field"><span>Opis (opcjonalnie)</span>
            <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />
          </label>
        </fieldset>

        <div className="two-sides">
          <fieldset className="panel side-panel side-panel-B">
            <legend><SideMark side="B" /> Aplikacja źródłowa</legend>
            <label className="field"><span>Nazwa aplikacji</span>
              <input value={bName} onChange={(e) => setBName(e.target.value)} required /></label>
            <RepoEditor side="B" repos={bRepos} onChange={setBRepos} />
          </fieldset>
          <fieldset className="panel side-panel side-panel-A">
            <legend><SideMark side="A" /> Aplikacja docelowa</legend>
            <label className="field"><span>Nazwa aplikacji</span>
              <input value={aName} onChange={(e) => setAName(e.target.value)} required /></label>
            <RepoEditor side="A" repos={aRepos} onChange={setARepos} />
          </fieldset>
        </div>

        <fieldset className="panel">
          <legend>Zakres analizy</legend>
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
            Uruchom analizę od razu po utworzeniu</label>
        </fieldset>
        {error && <div className="note error" role="alert">{error}</div>}
        <div className="row-end">
          <Link to="/" className="btn ghost">Anuluj</Link>
          <button className="btn primary" disabled={busy || scope.length === 0}>{busy ? 'Tworzenie…' : 'Utwórz projekt'}</button>
        </div>
      </form>
    </div>
  );
}
