import { FormEvent, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, Application, Repository, Role } from '../api';
import { useAsync } from '../hooks';
import { Banner, CardTitle, DataList, Drawer, DrawerSection, Empty, ErrorNote, PageHeader, Pill, RowMain, SideMark, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, shortSha } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';
import { RunAnalysis } from './Overview';
import { emptyRepo, RepoDraft, RepoFields } from './NewProject';

export function SetupPage() {
  const { projectId, source, target, refresh } = useProject();
  const closure = useAsync(() => api.closure(projectId), [projectId]);
  const shut = closure.data?.closed;
  const [closing, setClosing] = useState(false);
  return (
    <div className="page">
      <PageHeader
        title={pageTitle('setup')}
        subtitle="Repositories are scanned in read-only mode. Each scan creates an immutable snapshot of a specific commit."
        actions={shut ? undefined : <RunAnalysis />}
      />
      {closure.data?.closed && (
        <Banner tone="neu" icon="check" title="This migration is closed">
          <span>
            {closure.data.by} closed it on {fmtDate(closure.data.at!)}{closure.data.reason ? `: ${closure.data.reason.replace(/[.\s]+$/, '')}.` : '.'} The raw code the tool kept
            is gone; the decisions, mappings, gaps and the exit plan stay. A new scan or analysis is off.
          </span>
        </Banner>
      )}
      <div className="two-sides">
        {(['SOURCE', 'TARGET'] as Role[]).map((role) => {
          const app = role === 'SOURCE' ? source : target;
          return app
            ? <AppPanel key={role} app={app} />
            : <CreateApp key={role} projectId={projectId} role={role} onDone={refresh} />;
        })}
      </div>
      {closure.data && !shut && (
        <section className="frame">
          <CardTitle title="Close the migration" />
          <div className="inner stack">
            <p className="small">When the source application is switched off, close the migration: the raw code the tool kept is removed and no new scan or analysis is taken.</p>
            <div><button className="btn danger" onClick={() => setClosing(true)}>Close the migration…</button></div>
          </div>
        </section>
      )}
      <CloseDrawer open={closing} projectId={projectId} onClose={() => setClosing(false)} onClosed={() => { setClosing(false); closure.reload(); refresh(); }} />
    </div>
  );
}

/** Asks for the name of the project, as closing can not be undone. */
function CloseDrawer({ open, projectId, onClose, onClosed }: { open: boolean; projectId: string; onClose: () => void; onClosed: () => void }) {
  const project = useAsync(() => api.project(projectId), [projectId]);
  const [name, setName] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const right = !!project.data && name.trim() === project.data.name;
  const close = async () => {
    setBusy(true);
    setError(undefined);
    try { await api.closeMigration(projectId, { confirm: name, reason: reason.trim() || undefined }); setName(''); setReason(''); onClosed(); }
    catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  return (
    <Drawer open={open} onClose={onClose} title="Close the migration"
            footer={<button className="btn danger" disabled={!right || busy} onClick={close}>Close it for good</button>}>
      <div className="stack">
        <ErrorNote error={error ? new Error(error) : undefined} />
        <p>Closing <strong>cannot be undone</strong>. What happens:</p>
        <ul className="small">
          <li>The raw code the tool kept is removed: the excerpts of evidence and gaps, and the snippets of the scans and features.</li>
          <li>The decisions with who took them and why, the mappings, the gaps, the requirements and the exit plan stay.</li>
          <li>A new scan or analysis is off, since it would bring the code back.</li>
        </ul>
        <label className="field"><span>Type the name of the project to confirm{project.data ? `: ${project.data.name}` : ''}</span>
          <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
        </label>
        <label className="field"><span>Why (kept with the closing, optional)</span>
          <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} placeholder="for example: B was switched off on 1 December" />
        </label>
      </div>
    </Drawer>
  );
}

function CreateApp({ projectId, role, onDone }: { projectId: string; role: Role; onDone: () => void }) {
  const [name, setName] = useState('');
  const [error, setError] = useState<string>();
  const side = role === 'SOURCE' ? 'B' : 'A';
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.createApplication(projectId, { name, role }); onDone(); } catch (err) { setError((err as Error).message); }
  };
  return (
    <form className="frame" onSubmit={submit}>
      <CardTitle title={<><SideMark side={side} /> Application {side}</>} hint={role === 'SOURCE' ? 'source' : 'target'} />
      <div className="inner stack">
        <label className="field"><span>Name</span><input required value={name} onChange={(e) => setName(e.target.value)} /></label>
        {error && <div className="note error">{error}</div>}
        <div className="row-end"><button className="btn primary">Add application</button></div>
      </div>
    </form>
  );
}

/** What a scan found in a repository, in one line. */
function scanFacts(r: Repository): string | undefined {
  const s = r.latest_snapshot;
  if (!s || s.status !== 'COMPLETED') return undefined;
  const parts: [number, string, string][] = [
    [s.stats.routes, 'view', 'views'], [s.stats.endpoints, 'endpoint', 'endpoints'], [s.stats.entities, 'entity', 'entities'],
    [s.stats.integrations, 'integration', 'integrations'], [s.stats.tests, 'test', 'tests'],
  ];
  return parts.filter(([n]) => n > 0).map(([n, one, many]) => `${n} ${n === 1 ? one : many}`).join(' · ') || 'Nothing found';
}

function AppPanel({ app }: { app: Application }) {
  const side = app.role === 'SOURCE' ? 'B' : 'A';
  const repos = useAsync(() => api.repositories(app.id), [app.id], 4000);
  const [params, setParams] = useSearchParams();
  const openId = params.get('repo');
  const open = repos.data?.find((r) => r.id === openId);
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('repo', id); else n.delete('repo');
    setParams(n, { replace: true });
  };
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string>();

  const act = async (fn: () => Promise<unknown>) => {
    setError(undefined);
    try { await fn(); repos.reload(); return true; } catch (err) { setError((err as Error).message); return false; }
  };

  return (
    <section className="frame">
      <CardTitle title={<><SideMark side={side} /> {app.name}</>} hint={app.role === 'SOURCE' ? 'source' : 'target'}
                 actions={<button className="btn ghost small" onClick={() => setAdding(true)}><Icon name="plus" size={16} />Add repository</button>} />
      <ErrorNote error={repos.error ?? (error ? new Error(error) : undefined)} />
      <DataList
        label={`Repositories of ${app.name}`}
        columns={[{ width: 'minmax(0, 1fr)' }, { width: '140px', end: true }]}
        rows={repos.data ?? []}
        rowKey={(r) => r.id}
        selected={openId}
        onOpen={(r) => setOpen(r.id)}
        cells={(r) => {
          const s = r.latest_snapshot;
          return [
            <RowMain title={<>{r.name} <Tag>{r.kind}</Tag></>}
                     meta={<>
                       <span className="mono">{r.provider_url}{r.default_branch ? ` @ ${r.default_branch}` : ''}{s?.commit_sha ? ` · ${shortSha(s.commit_sha)}` : ''}</span>
                       {scanFacts(r) && <><br />{scanFacts(r)}</>}
                     </>} />,
            s ? <Pill kind="run" value={s.status} /> : <span className="small muted">Not scanned</span>,
          ];
        }}
        empty={<Empty icon="repo" title="No repositories yet"><p>Add the repositories of {app.name}.</p></Empty>}
      />

      <Drawer open={!!open} onClose={() => setOpen(null)} title={open?.name ?? 'Repository'}
              subtitle={open && <>
                <SideMark side={side} /><Tag>{open.kind}</Tag>
                {open.latest_snapshot ? <Pill kind="run" value={open.latest_snapshot.status} /> : <Tag>Not scanned</Tag>}
              </>}
              footer={open && <>
                <button className="btn ghost" onClick={async () => {
                  if (confirm(`Remove repository ${open.name} from the project?`) && await act(() => api.deleteRepository(open.id))) setOpen(null);
                }}>Remove</button>
                <button className="btn primary" disabled={open.latest_snapshot?.status === 'QUEUED' || open.latest_snapshot?.status === 'RUNNING'}
                        onClick={() => act(() => api.scan(open.id))}>
                  {open.latest_snapshot?.status === 'RUNNING' ? 'Scanning…' : 'Scan now'}
                </button>
              </>}>
        {open && <RepoDetail repo={open} />}
      </Drawer>
      <AddRepoDrawer open={adding} appName={app.name} side={side} onClose={() => setAdding(false)}
                     onAdd={async (r) => { if (await act(() => api.createRepository(app.id, { ...r, default_branch: r.default_branch || undefined }))) setAdding(false); }} />
    </section>
  );
}

/** What the last scan could read and what it could not, in words: a result of "nothing found" means something only next to this. */
function Readability({ repo }: { repo: Repository }) {
  const r = useAsync(() => api.readability(repo.id), [repo.id, repo.latest_snapshot?.id]);
  if (r.loading && !r.data) return null;
  if (!r.data) return <ErrorNote error={r.error} />;
  const d = r.data;
  return (
    <DrawerSection title="What the tool could read" icon="check">
      <ul className="small">{d.say.map((t) => <li key={t}>{t}</li>)}</ul>
      {d.stack.length > 0 && <ul className="small">{d.stack.map((t) => <li key={t}>{t}</li>)}</ul>}
      {d.read.length > 0 && (
        <>
          <p className="small muted">Read</p>
          <ul className="small">{d.read.map((x) => <li key={x.type}><strong>{x.files} .{x.type}</strong>: {x.reads}</li>)}</ul>
        </>
      )}
      {d.found && (
        <p className="small">Found: {Object.entries(d.found).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${n === 1 ? k.replace('_', ' ').replace(/ies$/, 'y').replace(/s$/, '') : k.replace('_', ' ')}`).join(', ') || 'nothing'}.</p>
      )}
      <details>
        <summary className="small">What the tool never reads</summary>
        <ul className="small">{d.never_read.map((t) => <li key={t}>{t}</li>)}</ul>
      </details>
      <p className="small muted">{d.read_only}</p>
    </DrawerSection>
  );
}

function RepoDetail({ repo }: { repo: Repository }) {
  const s = repo.latest_snapshot;
  return (
    <div className="stack">
      <p className="small mono">{repo.provider_url}{repo.default_branch ? ` @ ${repo.default_branch}` : ''}</p>
      {!s && <p className="small muted">Not scanned yet. It is scanned during the next analysis.</p>}
      {s && (
        <DrawerSection title="Latest scan" icon="search">
          <p className="small">
            {s.commit_sha && <>Commit <code>{shortSha(s.commit_sha)}</code> &middot; </>}{fmtDate(s.scanned_at ?? s.created_at)}
          </p>
          {scanFacts(repo) && <p className="small">{scanFacts(repo)}</p>}
          {s.services.length > 0 && <p className="small">Services: {s.services.map((x) => `${x.name}${x.framework ? ` (${x.framework})` : ''}`).join(', ')}</p>}
          {s.error && <div className="note error">{s.error}</div>}
        </DrawerSection>
      )}
      <Readability repo={repo} />
    </div>
  );
}

function AddRepoDrawer({ open, appName, side, onClose, onAdd }: {
  open: boolean; appName: string; side: 'B' | 'A'; onClose: () => void; onAdd: (r: RepoDraft) => void;
}) {
  const [repo, setRepo] = useState<RepoDraft>(emptyRepo);
  const submit = (e: FormEvent) => { e.preventDefault(); onAdd(repo); setRepo(emptyRepo()); };
  return (
    <Drawer open={open} onClose={onClose} title="Add repository" subtitle={<><SideMark side={side} /><span className="small muted">{appName}</span></>}
            footer={<>
              <button className="btn ghost" onClick={onClose}>Cancel</button>
              <button className="btn primary" type="submit" form={`add-repo-${side}`}>Add repository</button>
            </>}>
      <form id={`add-repo-${side}`} className="stack" onSubmit={submit}>
        <RepoFields repo={repo} side={side} onChange={(patch) => setRepo({ ...repo, ...patch })} />
      </form>
    </Drawer>
  );
}
