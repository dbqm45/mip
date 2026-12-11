import { useState } from 'react';
import { Link, NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom';
import { api, Application, Dashboard, getGroups, getUser, setGroups, setUser } from '../api';
import { useAsync } from '../hooks';
import { Banner, ErrorNote, HubContext, SideMark } from '../components/ui';
import { Icon, IconName, MipMark } from '../components/icons';
import { TERMS } from '../labels';

export interface ProjectCtx {
  projectId: string;
  apps: Application[];
  source?: Application;
  target?: Application;
  dashboard?: Dashboard;
  refresh: () => void;
}

export const useProject = () => useOutletContext<ProjectCtx>();

interface NavItem { to: string; label: string; icon: IconName }

/** The menu as the questions a person asks: where am I, what is in A, what is left, can B be switched off, what happened. */
const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  { label: '', items: [
    { to: '', label: 'Overview', icon: 'overview' },
    { to: 'decisions', label: 'Decisions', icon: 'inbox' },
  ] },
  { label: 'What is in A?', items: [
    { to: 'features', label: 'Features', icon: 'features' },
    { to: 'architecture', label: 'Architecture', icon: 'architecture' },
    { to: 'coverage', label: TERMS.referenceList, icon: 'file' },
  ] },
  { label: 'What is left?', items: [
    { to: 'gaps', label: 'Gaps', icon: 'gaps' },
    { to: 'backlog', label: 'Migration backlog', icon: 'backlog' },
    { to: 'verification', label: 'Verification', icon: 'verification' },
  ] },
  { label: 'Can B be switched off?', items: [
    { to: 'readiness', label: 'Readiness', icon: 'flag' },
  ] },
  { label: 'Record', items: [
    { to: 'history', label: 'History', icon: 'history' },
  ] },
];
const NAV = NAV_GROUPS.flatMap((g) => g.items);
/** In the foot of the sidebar, not in the menu. */
const SETUP: NavItem = { to: 'setup', label: 'Apps & repositories', icon: 'repo' };

/** A project page's title: its label in the menu, so the menu and the page header say the same. */
export function pageTitle(to: string): string {
  const item = to === SETUP.to ? SETUP : NAV.find((n) => n.to === to);
  if (!item) throw new Error(`No menu item for the page "${to}"`);
  return item.label;
}

/**
 * Screens that answer one question in several ways: one menu item, one title, and a row of views under the title.
 * `to` of a view is the path under the screen's own ('' for the first).
 */
export const HUBS: Record<string, { title: string; subtitle: string; views: { to: string; label: string }[] }> = {
  features: {
    title: pageTitle('features'), subtitle: 'Every feature of B and what A offers for it.',
    views: [{ to: '', label: 'Side by side' }, { to: 'list', label: 'List' }, { to: 'layers', label: 'By layer' }],
  },
  readiness: {
    title: pageTitle('readiness'), subtitle: 'Can A replace B, and can B be switched off?',
    views: [{ to: '', label: 'Criteria' }, { to: 'exit-plan', label: 'Exit plan' }, { to: 'analysis', label: 'How it was analysed' }],
  },
  history: {
    title: pageTitle('history'), subtitle: 'What was decided and what was analysed, newest first.',
    views: [{ to: '', label: 'Timeline' }, { to: 'runs', label: 'Analysis runs' }],
  },
};

/** The frame of a screen with views: its pages show the screen's title and the views in their header (PageHeader). */
export function HubLayout({ hub }: { hub: keyof typeof HUBS }) {
  const ctx = useProject();
  const h = HUBS[hub];
  const base = `/p/${ctx.projectId}/${hub}`;
  // the number of analysis runs beside their view
  const runs = useAsync(() => (hub === 'history' ? api.analyses(ctx.projectId) : Promise.resolve(undefined)),
    [hub, ctx.projectId, ctx.dashboard?.latest_analysis?.id, ctx.dashboard?.running_analysis?.id]);
  return (
    <HubContext.Provider value={{ ...h, views: h.views.map((v) => ({ to: v.to ? `${base}/${v.to}` : base, label: v.label, count: hub === 'history' && v.to === 'runs' ? runs.data?.length : undefined })) }}>
      <Outlet context={ctx} />
    </HubContext.Provider>
  );
}

/** The person at the foot of the sidebar: signed in through the company login, signed in locally, or a name typed in. */
export function SidebarUser() {
  const me = useAsync(() => api.me(), []);
  const [user, setU] = useState(getUser());
  return (
    <>
      {me.data?.auth === 'alb-oidc' ? (
        // signed in through the company login: the name is the person's own and cannot be changed here
        <div className="sb-user" title={me.data.roles.length ? `Roles: ${me.data.roles.join(', ')}` : undefined}>
          <span className="avatar" aria-hidden>{(me.data.name.trim()[0] ?? '?').toUpperCase()}</span>
          <span className="sb-user-text">
            <span className="small muted">Signed in as</span>
            <strong className="sb-user-name">{me.data.name}</strong>
          </span>
        </div>
      ) : me.data?.auth === 'dev' ? (
        // local work: sign in as anybody, with the groups chosen here (the roles follow from them)
        <div className="sb-user dev-user">
          <span className="avatar" aria-hidden>{(user.trim()[0] ?? 'd').toUpperCase()}</span>
          <span className="sb-user-text">
            <span className="small muted">Local sign-in{me.data.roles.length ? ` · ${me.data.roles.join(', ')}` : ''}</span>
            <input value={user} placeholder="dev" aria-label="Name"
                   onChange={(e) => setU(e.target.value)}
                   onBlur={() => { if (user !== getUser()) { setUser(user); window.location.reload(); } }}
                   onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
            {me.data.dev_groups.map((g) => (
              <label key={g} className="small dev-group">
                <input type="checkbox" checked={getGroups().includes(g)}
                       onChange={(e) => {
                         setGroups(e.target.checked ? [...getGroups(), g] : getGroups().filter((x) => x !== g));
                         window.location.reload(); // the roles are read again
                       }} /> {g}
              </label>
            ))}
          </span>
        </div>
      ) : (
        <label className="sb-user">
          <span className="avatar" aria-hidden>{(user.trim()[0] ?? '?').toUpperCase()}</span>
          <span className="sb-user-text">
            <span className="small muted">Reviewer</span>
            <input value={user} placeholder="Your name or login" onChange={(e) => { setU(e.target.value); setUser(e.target.value); }} />
          </span>
        </label>
      )}
    </>
  );
}

/** The frame of the pages outside a project: all projects and the activity of everybody. */
export function WorkspaceLayout() {
  return (
    <div className="shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="sidebar" aria-label="Main menu">
        <Link to="/" className="sb-logo" aria-label="MIP: all projects"><MipMark /><span>MIP</span></Link>
        <nav className="sb-nav" aria-label="Main">
          <div className="sb-group">
            <NavLink to="/" end className={({ isActive }) => (isActive ? 'active' : '')}><Icon name="home" size={18} /><span className="grow">Projects</span></NavLink>
            <NavLink to="/activity" className={({ isActive }) => (isActive ? 'active' : '')}><Icon name="history" size={18} /><span className="grow">Activity</span></NavLink>
          </div>
        </nav>
        <div className="sb-foot"><SidebarUser /></div>
      </aside>
      <main className="workspace">
        <div className="workspace-body" id="main" tabIndex={-1}><Outlet /></div>
      </main>
    </div>
  );
}

export function ProjectLayout() {
  const { projectId = '' } = useParams();
  const project = useAsync(() => api.project(projectId), [projectId]);
  const apps = useAsync(() => api.applications(projectId), [projectId]);
  const dash = useAsync(() => api.dashboard(projectId), [projectId], 3000);
  const me = useAsync(() => api.me(), []);
  const spend = useAsync(() => api.aiSpend(), [dash.data?.latest_analysis?.id]);
  const changes = useAsync(() => api.changes(projectId), [projectId, dash.data?.latest_analysis?.id, dash.data?.running_analysis?.id]);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error>();
  const queue = useAsync(() => api.decisionQueue(projectId), [projectId, dash.data?.latest_analysis?.id]);

  const list = apps.data ?? [];
  const ctx: ProjectCtx = {
    projectId,
    apps: list,
    source: list.find((a) => a.role === 'SOURCE'),
    target: list.find((a) => a.role === 'TARGET'),
    dashboard: dash.data,
    refresh: () => { dash.reload(); apps.reload(); queue.reload(); changes.reload(); },
  };
  const k = dash.data?.kpi;
  const counts: Record<string, number | undefined> = { decisions: queue.data?.total, gaps: k?.open_gaps };
  const pendingChanges = (changes.data?.pending.source ?? 0) + (changes.data?.pending.target ?? 0);
  const refreshAnalysis = async () => {
    setRefreshing(true);
    try { await api.refresh(projectId); setRefreshError(undefined); ctx.refresh(); } catch (e) { setRefreshError(e as Error); } finally { setRefreshing(false); }
  };

  return (
    <div className="shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="sidebar" aria-label="Project menu">
        <Link to="/" className="sb-logo" aria-label="MIP: all projects"><MipMark /><span>MIP</span></Link>
        <Link to="" className="sb-project" aria-label={`Project ${project.data?.name ?? ''}: overview`}>
          <strong>{project.data?.name ?? '…'}</strong>
          <span className="sb-project-apps" title={`${ctx.source?.name ?? 'Source'} → ${ctx.target?.name ?? 'Target'}`}>
            <SideMark side="B" /><span>Legacy</span><span className="sb-project-link" aria-hidden /><SideMark side="A" /><span>Target</span>
          </span>
        </Link>

        <nav className="sb-nav" aria-label="Views">
          {NAV_GROUPS.map((g) => (
            <div key={g.label} className="sb-group" role={g.label ? 'group' : undefined} aria-label={g.label || undefined}>
              {g.label && <span className="sb-group-label" aria-hidden>{g.label}</span>}
              {g.items.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === ''} className={({ isActive }) => (isActive ? 'active' : '')}>
                  <Icon name={n.icon} size={18} />
                  <span className="grow">{n.label}</span>
                  {!!counts[n.to] && <span className="count" aria-label={`${counts[n.to]} to do`}>{counts[n.to]}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="sb-foot">
          {dash.data?.running_analysis && (
            <div className="sb-running" role="status"><Icon name="progress" size={16} stroke={2.4} className="spin" /> Analysis in progress</div>
          )}
          <NavLink to={SETUP.to} className={({ isActive }) => (isActive ? 'active' : '')}><Icon name={SETUP.icon} size={18} /><span className="grow">{SETUP.label}</span></NavLink>
          <Link to="/"><Icon name="home" size={18} /><span className="grow">All projects</span></Link>
          <SidebarUser />
        </div>
      </aside>

      <main className="workspace">
        <div className="workspace-body" id="main" tabIndex={-1}>
          <ErrorNote error={project.error} />
          {spend.data?.alert && (
            <Banner tone={spend.data.exhausted ? 'bad' : 'wa'} icon="alert"
                    title={spend.data.exhausted ? 'The AI budget of the month is used up' : 'The AI budget of the month is almost used up'}>
              <span>
                {`$${spend.data.spent_usd.toFixed(2)} of $${spend.data.month_budget_usd} (${Math.round((spend.data.share ?? 0) * 100)}%) in ${spend.data.month}.`}
                {spend.data.exhausted ? ' No more calls to the model are made: mappings come from the vocabulary and are flagged for review.' : ''}
              </span>
            </Banner>
          )}
          {me.data?.read_only && (
            <Banner tone="neu" icon="check" title="You are a viewer">
              <span>You can read everything here. Nothing can be changed with your role, so the buttons that change something will be refused.</span>
            </Banner>
          )}
          {pendingChanges > 0 && (
            <Banner tone="wa" icon="alert"
                    actions={<>
                      <button className="btn small primary" disabled={refreshing || !!dash.data?.running_analysis} onClick={refreshAnalysis}>Rescan and analyse</button>
                      <ErrorNote error={refreshError} />
                    </>}>
              <span className="grow"><strong>{pendingChanges} {pendingChanges === 1 ? 'push' : 'pushes'}</strong> since the last analysis
                {changes.data && changes.data.repositories.length > 0 && ` (${changes.data.repositories.join(', ')})`}. Results may be out of date.</span>
            </Banner>
          )}
          <Outlet context={ctx} />
        </div>
      </main>
    </div>
  );
}
