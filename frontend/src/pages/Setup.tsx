import { FormEvent, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, Application, Repository, Role } from '../api';
import { useAsync } from '../hooks';
import { Banner, Drawer, DrawerSection, Empty, ErrorNote, PageHeader, Pill, SideMark, StateList } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, shortSha } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';
import { emptyRepo, RepoDraft, RepoFields } from './NewProject';

const KIND_LABEL: Record<string, string> = { BACKEND: 'Backend', FRONTEND: 'Frontend', LIBRARY: 'Library', OTHER: 'Other' };
const kindLabel = (k: string) => KIND_LABEL[k] ?? k;

export function SetupPage() {
  const { projectId, source, target, refresh } = useProject();
  const closure = useAsync(() => api.closure(projectId), [projectId]);
  const shut = closure.data?.closed;
  const [closing, setClosing] = useState(false);
  return (
    <div className="page">
      <PageHeader
        title={pageTitle('setup')}
        subtitle="The code MIP reads. Every scan is tied to a commit, so each result can be traced back."
      />
      {closure.data?.closed && (
        <Banner tone="neu" icon="check" title="This migration is closed">
          <span>
            {closure.data.by} closed it on {fmtDate(closure.data.at!)}{closure.data.reason ? `: ${closure.data.reason.replace(/[.\s]+$/, '')}.` : '.'} The raw code the tool kept
            is gone; the decisions, mappings, gaps and the exit plan stay. A new scan or analysis is off.
          </span>
        </Banner>
      )}
      {(['SOURCE', 'TARGET'] as Role[]).map((role) => {
        const app = role === 'SOURCE' ? source : target;
        return app
          ? <AppPanel key={role} app={app} closed={!!shut} />
          : <CreateApp key={role} projectId={projectId} role={role} onDone={refresh} />;
      })}
      {closure.data && !shut && (
        <section className="panel close-row" aria-labelledby="close-title">
          <div className="grow">
            <h2 id="close-title" className="form-section-title">Close the migration</h2>
            <p className="small muted">When application B is switched off: the raw code the tool kept is removed, and no new scan or analysis is taken.</p>
          </div>
          <button className="btn danger" onClick={() => setClosing(true)}>Close the migration…</button>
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
    <Drawer open={open} onClose={onClose} title="Close the migration" subtitle={<span className="muted">For when application B is switched off.</span>}
            footer={<>
              <button className="btn danger" disabled={!right || busy} onClick={close}>Close it for good</button>
              <button className="btn ghost" onClick={onClose}>Cancel</button>
            </>}>
      <div className="stack">
        <ErrorNote error={error ? new Error(error) : undefined} />
        <div className="note error strong" role="note"><Icon name="alert" size={18} />Closing cannot be undone.</div>
        <DrawerSection title="What happens" bare>
          <StateList kind="reach" items={[
            { value: 'REMOVED', text: <><strong>Removed:</strong> the raw code the tool kept: the excerpts of evidence and gaps, and the snippets of the scans and features.</> },
            { value: 'STAYS', text: <><strong>Stays:</strong> the decisions with who took them and why, the pairs, the gaps, the findings and the exit plan.</> },
            { value: 'SWITCHED_OFF', text: <><strong>Switched off:</strong> a new scan or analysis, since it would bring the code back.</> },
          ]} />
        </DrawerSection>
        <label className="field"><span className="field-label">Type the name of the project to confirm</span>
          <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
          {project.data && <code className="small">{project.data.name}</code>}
        </label>
        <label className="field"><span className="field-label">Why (kept with the closing, optional)</span>
          <textarea rows={4} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} placeholder="for example: B was switched off on 1 December" />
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
    <form className="panel stack" onSubmit={submit}>
      <h2 className="form-app-title"><SideMark side={side} />{role === 'SOURCE' ? 'Legacy application' : 'Target application'}</h2>
      <label className="field"><span className="field-label">Application name</span><input required value={name} onChange={(e) => setName(e.target.value)} /></label>
      {error && <div className="note error">{error}</div>}
      <div><button className="btn primary">Add application</button></div>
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

function AppPanel({ app, closed }: { app: Application; closed: boolean }) {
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
  const list = repos.data ?? [];
  const busy = (r: Repository) => r.latest_snapshot?.status === 'QUEUED' || r.latest_snapshot?.status === 'RUNNING';

  const act = async (fn: () => Promise<unknown>) => {
    setError(undefined);
    try { await fn(); repos.reload(); return true; } catch (err) { setError((err as Error).message); return false; }
  };
  const titleId = `app-${app.id}`;
  return (
    <section className="panel table-panel" aria-labelledby={titleId}>
      <div className="table-head">
        <div className="row-wrap">
          <SideMark side={side} /><h2 id={titleId} className="form-section-title">{app.name}</h2>
          <span className="small muted">{list.length} {list.length === 1 ? 'repository' : 'repositories'}</span>
        </div>
        {!closed && (
          <div className="row-wrap">
            <button className="btn small" disabled={!list.length || list.some(busy)}
                    onClick={() => act(() => Promise.all(list.map((r) => api.scan(r.id))))}>Scan again</button>
            <button className="btn small" onClick={() => setAdding(true)}><Icon name="plus" size={16} />Add repository</button>
          </div>
        )}
      </div>
      <ErrorNote error={repos.error ?? (error ? new Error(error) : undefined)} />
      {repos.data && list.length === 0 && <Empty icon="repo" title="No repositories yet"><p>Add the repositories of {app.name}.</p></Empty>}
      {list.length > 0 && (
        <div className="table-scroll">
          <table className="table repo-table">
            <thead>
              <tr><th>Repository</th><th>Kind</th><th>Path</th><th>Scanned commit</th>
                <th className="num">Files</th><th className="num">Endpoints</th><th className="num">Screens</th><th className="num">Tests</th></tr>
            </thead>
            <tbody>
              {list.map((r) => {
                const s = r.latest_snapshot;
                const st = s?.status === 'COMPLETED' ? s.stats : undefined;
                const langs = Object.keys(st?.languages ?? {}).join(', ');
                return (
                  <tr key={r.id} className={openId === r.id ? 'is-selected' : undefined}>
                    <td>
                      <button type="button" className="link-cell" onClick={() => setOpen(r.id)} aria-haspopup="dialog">
                        <span><strong>{r.name}</strong>
                          <span className="small muted">{[langs, r.default_branch].filter(Boolean).join(' · ')}</span></span>
                      </button>
                    </td>
                    <td>{kindLabel(r.kind)}</td>
                    <td><code className="small wrap-anywhere">{r.provider_url}</code></td>
                    <td>{s?.status === 'COMPLETED'
                      ? <code className="small wrap-anywhere">{s.commit_sha ?? '—'}</code>
                      : s ? <Pill kind="run" value={s.status} title={s.error ?? undefined} /> : <span className="small muted">Not scanned</span>}</td>
                    <td className="num">{st?.files_scanned ?? '—'}</td>
                    <td className="num">{st?.endpoints ?? '—'}</td>
                    <td className="num">{st?.routes ?? '—'}</td>
                    <td className="num">{st?.tests ?? '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <Drawer open={!!open} onClose={() => setOpen(null)} title={open?.name ?? 'Repository'}
              subtitle={open && <>
                <SideMark side={side} /><span className="tag">{kindLabel(open.kind)}</span>
                {open.latest_snapshot ? <Pill kind="run" value={open.latest_snapshot.status} /> : <span className="small muted">Not scanned</span>}
              </>}
              footer={open && !closed && <>
                <button className="btn primary" disabled={busy(open)} onClick={() => act(() => api.scan(open.id))}>
                  <Icon name="play" size={16} />{open.latest_snapshot?.status === 'RUNNING' ? 'Scanning…' : 'Scan now'}
                </button>
                <button className="btn ghost danger" onClick={async () => {
                  if (confirm(`Remove repository ${open.name} from the project?`) && await act(() => api.deleteRepository(open.id))) setOpen(null);
                }}>Remove</button>
              </>}>
        {open && <RepoDetail repo={open} />}
      </Drawer>
      <AddRepoDrawer open={adding} appName={app.name} side={side} onClose={() => setAdding(false)}
                     onAdd={async (r) => { if (await act(() => api.createRepository(app.id, { ...r, default_branch: r.default_branch || undefined }))) setAdding(false); }} />
    </section>
  );
}

/** What the last scan read and found, what the tool can never read, and that it only reads. */
function RepoDetail({ repo }: { repo: Repository }) {
  const s = repo.latest_snapshot;
  const r = useAsync(() => api.readability(repo.id), [repo.id, s?.id]);
  const d = r.data;
  const found = d?.found
    ? Object.entries(d.found).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${n === 1 ? k.replace('_', ' ').replace(/ies$/, 'y').replace(/s$/, '') : k.replace('_', ' ')}`).join(', ')
    : '';
  return (
    <div className="stack">
      <code className="small muted">{repo.provider_url}{repo.default_branch ? ` @ ${repo.default_branch}` : ''}</code>
      {!s && <p className="small muted">Not scanned yet. It is scanned during the next analysis.</p>}
      {s && (
        <dl className="facts is-rows repo-facts">
          <div><dt>Latest scan</dt><dd><code>{shortSha(s.commit_sha)}</code><span className="muted">· {fmtDate(s.scanned_at ?? s.created_at)}</span></dd></div>
          {scanFacts(repo) && <div><dt>Found</dt><dd className="strong">{scanFacts(repo)}</dd></div>}
          {s.services.length > 0 && (
            <div><dt>Services</dt><dd>{s.services.map((x, i) => <span key={x.id}>{x.name}{x.framework && <span className="muted"> ({x.framework})</span>}{i < s.services.length - 1 ? ',' : ''}</span>)}</dd></div>
          )}
        </dl>
      )}
      {s?.error && <div className="note error">{s.error}</div>}
      <ErrorNote error={r.error} />
      {d && (
        <>
          <DrawerSection title="What the tool could read" bare>
            <StateList kind="reach" items={[
              ...d.say, ...d.stack,
              ...d.read.map((x) => `${x.files} .${x.type} ${x.files === 1 ? 'file' : 'files'}: ${x.reads}.`),
              ...(found ? [`Found ${found}.`] : []),
            ].map((text) => ({ value: 'READ', text }))} />
          </DrawerSection>
          <DrawerSection title="What the tool never reads" bare>
            <StateList kind="reach" items={d.never_read.map((text) => ({ value: 'NEVER_READ', text }))} />
          </DrawerSection>
          <p className="soft-box is-row small"><Icon name="help" size={16} />{d.read_only}</p>
        </>
      )}
    </div>
  );
}

function AddRepoDrawer({ open, appName, side, onClose, onAdd }: {
  open: boolean; appName: string; side: 'B' | 'A'; onClose: () => void; onAdd: (r: RepoDraft) => void;
}) {
  const [repo, setRepo] = useState<RepoDraft>(emptyRepo);
  const submit = (e: FormEvent) => { e.preventDefault(); onAdd(repo); setRepo(emptyRepo()); };
  return (
    <Drawer open={open} onClose={onClose} title="Add repository" subtitle={<><SideMark side={side} /><span className="muted">{appName}</span></>}
            footer={<>
              <button className="btn primary" type="submit" form={`add-repo-${side}`}><Icon name="plus" size={16} />Add repository</button>
              <button className="btn ghost" onClick={onClose}>Cancel</button>
            </>}>
      <form id={`add-repo-${side}`} className="stack" onSubmit={submit}>
        <RepoFields repo={repo} side={side} onChange={(patch) => setRepo({ ...repo, ...patch })} />
        <p className="soft-box is-row small"><Icon name="help" size={16} />The scan only reads: it clones a copy and never changes, or pushes to, the repository.</p>
      </form>
    </Drawer>
  );
}
