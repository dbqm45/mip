import { FormEvent, Fragment, ReactNode, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, FeatureDetail, Repository, VerificationRun } from '../api';
import { useAsync } from '../hooks';
import {
  Confidence, Drawer, Empty, ErrorNote, EvidenceList, Loading, Pager, Select, SideMark, StatusBadge, Tag,
} from '../components/ui';
import { fmtDate, RUN_STATUS_LABEL, shortSha, STATUS_LABEL } from '../labels';
import { useProject } from './ProjectLayout';

const LIMIT = 100;

export function FeaturesPage() {
  const { projectId, source, target, dashboard } = useProject();
  const [params, setParams] = useSearchParams();
  const side = (params.get('side') ?? 'B') as 'A' | 'B';
  const app = side === 'B' ? source : target;
  const [status, setStatus] = useState('');
  const [capability, setCapability] = useState('');
  const [q, setQ] = useState('');
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const caps = useAsync(() => api.capabilities(projectId), [projectId]);
  const list = useAsync(
    () => (app ? api.features(app.id, { status: status || undefined, capability: capability || undefined, q: q || undefined, page, limit: LIMIT })
      : Promise.resolve(undefined)),
    [app?.id, status, capability, q, page, dashboard?.latest_analysis?.id],
  );
  const open = params.get('open');
  const set = (k: string, v: string | null) => {
    const n = new URLSearchParams(params);
    if (v) n.set(k, v); else n.delete(k);
    setParams(n, { replace: true });
  };

  const groups = new Map<string, NonNullable<typeof list.data>['items']>();
  list.data?.items.forEach((f) => {
    const k = f.business_capability ?? 'Bez obszaru';
    groups.set(k, [...(groups.get(k) ?? []), f]);
  });

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Katalog funkcjonalności</h1>
          <p className="muted">Funkcjonalności biznesowe wykryte w kodzie, z dowodami: repozytorium, plik, symbol i commit.</p>
        </div>
        <button className="btn ghost" onClick={() => setAdding(true)} disabled={!app}>Dodaj ręcznie</button>
      </header>

      <div className="segmented" role="tablist">
        {(['B', 'A'] as const).map((s) => (
          <button key={s} role="tab" aria-selected={side === s} className={side === s ? 'on' : ''}
                  onClick={() => { set('side', s); setPage(1); }}>
            <SideMark side={s} /> {s === 'B' ? source?.name ?? 'Aplikacja B' : target?.name ?? 'Aplikacja A'}
          </button>
        ))}
      </div>

      <div className="filters">
        <Select label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1); }}
                options={[['', 'Wszystkie'], ...Object.entries(STATUS_LABEL)]} />
        <Select label="Obszar" value={capability} onChange={(v) => { setCapability(v); setPage(1); }}
                options={[['', 'Wszystkie'], ...(caps.data ?? []).map((c): [string, string] => [c, c])]} />
        <label className="field inline grow"><span>Szukaj</span>
          <input type="search" placeholder="nazwa, klucz, endpoint" onKeyDown={(e) => e.key === 'Enter' && setQ((e.target as HTMLInputElement).value)}
                 onBlur={(e) => setQ(e.target.value)} />
        </label>
      </div>

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && list.data.items.length === 0 && (
        <Empty title="Brak funkcjonalności">
          <p>Katalog powstaje podczas analizy. Jeśli analiza już się odbyła, zmień filtry.</p>
        </Empty>
      )}
      {[...groups.entries()].map(([cap, items]) => (
        <section key={cap} className="feat-group">
          <h2>{cap} <span className="muted small">{items.length}</span></h2>
          <ul className="feat-list">
            {items.map((f) => (
              <li key={f.id}>
                <button className="feat-row" onClick={() => set('open', f.id)}>
                  <span className="fr-name">
                    <strong>{f.name}</strong>
                    <span className="small muted">{f.description}</span>
                  </span>
                  <span className="fr-tags">
                    {f.manual && <Tag tone="warn">ręcznie</Tag>}
                    {f.components?.secured && <Tag title="Wykryto reguły autoryzacji">autoryzacja</Tag>}
                    <Tag tone="ev">{f.evidence_count} dowodów</Tag>
                  </span>
                  <StatusBadge status={f.status} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}

      <FeatureDrawer id={open} onClose={() => set('open', null)} />
      {app && <AddFeatureDrawer open={adding} appId={app.id} onClose={() => setAdding(false)} onDone={() => { setAdding(false); list.reload(); }} />}
    </div>
  );
}

function FeatureDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { target } = useProject();
  const [f, setF] = useState<FeatureDetail>();
  const [runs, setRuns] = useState<VerificationRun[]>([]);
  const [error, setError] = useState<string>();
  const repos = useAsync(() => (target ? api.repositories(target.id) : Promise.resolve([] as Repository[])), [target?.id]);

  const load = () => {
    if (!id) return;
    api.feature(id).then(setF).catch((e) => setError(e.message));
    api.featureVerifications(id).then(setRuns).catch(() => undefined);
  };
  useEffect(() => { setF(undefined); setRuns([]); setError(undefined); load(); }, [id]); // eslint-disable-line

  const c = f?.components ?? {};
  return (
    <Drawer open={!!id} onClose={onClose} wide title={f?.name ?? 'Funkcjonalność'}>
      {error && <div className="note error">{error}</div>}
      {!f && !error && <Loading />}
      {f && (
        <div className="stack">
          <div className="row-wrap">
            <StatusBadge status={f.status} />
            <span className="mono small">{f.key}</span>
            <Confidence value={f.confidence} />
            {f.mapping_id && <Link className="link" to={`../mapping?open=${f.mapping_id}`}>Otwórz mapowanie</Link>}
          </div>
          {f.description && <p>{f.description}</p>}
          {f.mapped_from.length > 0 && (
            <p className="small">Odpowiednik dla funkcjonalności B:{' '}
              {f.mapped_from.map((m) => <Link key={m.mapping_id} className="link" to={`../mapping?open=${m.mapping_id}`}>{m.name}</Link>)
                .reduce<ReactNode[]>((a, x, i) => (i ? [...a, ', ', x] : [x]), [])}
            </p>
          )}
          <section className="comp-grid">
            <Comp title="Endpointy API" items={(c.api_endpoints ?? []).map((e: any) => `${e.method} ${e.path}${e.secured ? '  🔒' : ''}`)} mono />
            <Comp title="Widoki UI" items={(c.frontend_routes ?? []).map((r: any) => `${r.path}${r.component ? ` (${r.component})` : ''}`)} mono />
            <Comp title="Encje danych" items={(c.data_entities ?? []).map((e: any) => e.table ? `${e.name} → ${e.table}` : e.name)} />
            <Comp title="Integracje" items={(c.integrations ?? []).map((i: any) => `${i.type}: ${i.name}`)} />
            <Comp title="Testy" items={(c.tests ?? []).map((t: any) => t.file)} mono />
            <Comp title="Serwisy" items={c.services ?? []} />
          </section>
          <section>
            <h3>Dowody</h3>
            <EvidenceList items={f.evidence} />
          </section>
          <VerificationBox featureId={f.id} repos={repos.data ?? []} runs={runs} onRun={load} />
        </div>
      )}
    </Drawer>
  );
}

function Comp({ title, items, mono }: { title: string; items: string[]; mono?: boolean }) {
  return (
    <div className="comp">
      <h4>{title}</h4>
      {items.length ? <ul>{items.map((x, i) => <li key={i} className={mono ? 'mono small' : 'small'}>{x}</li>)}</ul>
        : <p className="small muted">brak</p>}
    </div>
  );
}

export function VerificationBox({ featureId, repos, runs, onRun }: {
  featureId: string; repos: Repository[]; runs: VerificationRun[]; onRun: () => void;
}) {
  const [repo, setRepo] = useState('');
  const [command, setCommand] = useState('');
  const [suite, setSuite] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(undefined);
    try {
      await api.verify(featureId, { repository_id: repo || undefined, command, test_suite: suite || undefined });
      setTimeout(onRun, 800);
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  return (
    <section className="panel">
      <h3>Weryfikacja testami</h3>
      <p className="small muted">Uruchamia polecenie testowe w repozytorium aplikacji A. Wynik pozytywny na analizowanym snapshotcie
        jest jedynym sposobem na status „Zweryfikowane”.</p>
      <form className="verify-form" onSubmit={submit}>
        <select aria-label="Repozytorium A" value={repo} onChange={(e) => setRepo(e.target.value)}>
          <option value="">Repozytorium A: wybierz automatycznie</option>
          {repos.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <input aria-label="Polecenie" required placeholder="np. pytest tests/test_accounts.py" value={command}
               onChange={(e) => setCommand(e.target.value)} />
        <input aria-label="Zestaw testów" placeholder="zestaw (opcjonalnie)" value={suite} onChange={(e) => setSuite(e.target.value)} />
        <button className="btn primary" disabled={busy}>Uruchom testy</button>
      </form>
      {error && <div className="note error">{error}</div>}
      {runs.length > 0 && <RunsTable runs={runs} />}
    </section>
  );
}

export function RunsTable({ runs, withFeature }: { runs: VerificationRun[]; withFeature?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <table className="table">
      <thead>
        <tr>
          {withFeature && <th>Funkcjonalność</th>}
          <th>Wynik</th><th>Polecenie</th><th>Commit A</th><th>Zakończono</th><th />
        </tr>
      </thead>
      <tbody>
        {runs.map((r) => (
          <Fragment key={r.id}>
            <tr>
              {withFeature && <td>{r.feature_name}</td>}
              <td><span className={`result res-${r.result}`}>{RUN_STATUS_LABEL[r.result] ?? r.result}</span>
                {r.on_current_snapshot === false && r.commit_sha && <span className="small muted"> (stary snapshot)</span>}</td>
              <td className="mono small">{r.command}</td>
              <td className="mono small" title={r.commit_sha ?? ''}>{shortSha(r.commit_sha)}</td>
              <td className="small">{fmtDate(r.finished_at)}</td>
              <td>{r.output && <button className="btn ghost small" onClick={() => setOpen(open === r.id ? null : r.id)}>
                {open === r.id ? 'Ukryj log' : 'Log'}</button>}</td>
            </tr>
            {open === r.id && (
              <tr key={`${r.id}-out`}><td colSpan={withFeature ? 6 : 5}><pre className="log">{r.output}</pre></td></tr>
            )}
          </Fragment>
        ))}
      </tbody>
    </table>
  );
}

function AddFeatureDrawer({ open, appId, onClose, onDone }: { open: boolean; appId: string; onClose: () => void; onDone: () => void }) {
  const [key, setKey] = useState('');
  const [name, setName] = useState('');
  const [cap, setCap] = useState('');
  const [desc, setDesc] = useState('');
  const [error, setError] = useState<string>();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.createFeature(appId, { key, name, business_capability: cap || undefined, description: desc || undefined });
      setKey(''); setName(''); setCap(''); setDesc('');
      onDone();
    } catch (err) { setError((err as Error).message); }
  };
  return (
    <Drawer open={open} onClose={onClose} title="Dodaj funkcjonalność ręcznie">
      <form className="stack" onSubmit={submit}>
        <p className="small muted">Użyj, gdy analiza nie wykryła funkcjonalności, którą zna zespół. Funkcjonalność ręczna nie jest
          usuwana przy kolejnych analizach.</p>
        <label className="field"><span>Klucz</span><input required value={key} onChange={(e) => setKey(e.target.value)} placeholder="customer.merge" /></label>
        <label className="field"><span>Nazwa</span><input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Customer — scalanie duplikatów" /></label>
        <label className="field"><span>Obszar biznesowy</span><input value={cap} onChange={(e) => setCap(e.target.value)} placeholder="Customer Management" /></label>
        <label className="field"><span>Opis</span><textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
        {error && <div className="note error">{error}</div>}
        <div className="row-end"><button className="btn primary">Dodaj funkcjonalność</button></div>
      </form>
    </Drawer>
  );
}
