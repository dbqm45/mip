import { FormEvent, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate, useOutletContext, useParams } from 'react-router-dom';
import { api, Application, Dashboard, getGroups, getUser, setGroups, setUser } from '../api';
import { useAsync } from '../hooks';
import { Banner, ErrorNote, SideMark } from '../components/ui';
import { Icon, IconName, MipMark } from '../components/icons';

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

/** The menu in the order of the work: what needs me, what the tool found, how far the migration is, what happened. */
const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  { label: '', items: [
    { to: '', label: 'Decisions', icon: 'inbox' },
    { to: 'overview', label: 'Overview', icon: 'overview' },
    { to: 'exit-plan', label: 'Exit plan', icon: 'forward' },
  ] },
  { label: 'Explore', items: [
    { to: 'compare', label: 'Compare', icon: 'compare' },
    { to: 'architecture', label: 'Architecture', icon: 'architecture' },
    { to: 'mapping', label: 'Mapping', icon: 'mapping' },
    { to: 'features', label: 'Features', icon: 'features' },
    { to: 'coverage', label: 'Reference coverage', icon: 'file' },
  ] },
  { label: 'Assess', items: [
    { to: 'assessment', label: 'Assessment', icon: 'checkDouble' },
    { to: 'readiness', label: 'Readiness', icon: 'flag' },
    { to: 'gaps', label: 'Gaps', icon: 'gaps' },
    { to: 'backlog', label: 'Migration backlog', icon: 'backlog' },
    { to: 'verification', label: 'Verification', icon: 'verification' },
  ] },
  { label: 'Record', items: [
    { to: 'timeline', label: 'Timeline', icon: 'timeline' },
    { to: 'history', label: 'Analysis history', icon: 'history' },
  ] },
];
const NAV = NAV_GROUPS.flatMap((g) => g.items);
/** Reached from the sidebar's Manage link, not from a menu item. */
const SETUP: NavItem = { to: 'setup', label: 'Applications & repositories', icon: 'repo' };

/** A project page's title: its label in the menu, so the menu, the breadcrumb and the page header say the same. */
export function pageTitle(to: string): string {
  const item = to === SETUP.to ? SETUP : NAV.find((n) => n.to === to);
  if (!item) throw new Error(`No menu item for the page "${to}"`);
  return item.label;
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
  const [user, setU] = useState(getUser());
  const nav = useNavigate();
  const loc = useLocation();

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
  const counts: Record<string, number | undefined> = { '': queue.data?.total, mapping: k?.review_pending, gaps: k?.open_gaps };
  const pendingChanges = (changes.data?.pending.source ?? 0) + (changes.data?.pending.target ?? 0);
  const refreshAnalysis = async () => {
    setRefreshing(true);
    try { await api.refresh(projectId); setRefreshError(undefined); ctx.refresh(); } catch (e) { setRefreshError(e as Error); } finally { setRefreshing(false); }
  };
  const section = loc.pathname.split('/')[3] ?? '';
  const crumb = section === SETUP.to || NAV.some((n) => n.to === section) ? pageTitle(section) : pageTitle('');

  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = new FormData(e.currentTarget).get('q')?.toString().trim();
    nav(q ? `mapping?q=${encodeURIComponent(q)}` : 'mapping');
  };

  return (
    <div className="shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="sidebar" aria-label="Project menu">
        <Link to="/" className="sb-switch" aria-label={`Project ${project.data?.name ?? ''}. Switch project`}>
          <MipMark />
          <span className="sb-switch-text">
            <strong>{project.data?.name ?? '…'}</strong>
            <span>MIP · B → A migration</span>
          </span>
          <Icon name="chevronDown" size={16} className="muted" />
        </Link>

        <nav className="sb-nav" aria-label="Views">
          {NAV_GROUPS.map((g) => (
            <div key={g.label} className="sb-group" role={g.label ? 'group' : undefined} aria-label={g.label || undefined}>
              {g.label && <span className="sb-group-label" aria-hidden>{g.label}</span>}
              {g.items.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === ''} className={({ isActive }) => (isActive ? 'active' : '')}>
                  <Icon name={n.icon} size={20} />
                  <span className="grow">{n.label}</span>
                  {!!counts[n.to] && <span className="count" aria-label={`${counts[n.to]} to do`}>{counts[n.to]}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="sb-sep" role="separator" />

        <div className="sb-apps">
          <div className="sb-apps-head">
            <span>Applications</span>
            <Link to="setup" className="small muted">Manage ›</Link>
          </div>
          {ctx.source && (
            <Link to="setup" className="sb-app">
              <SideMark side="B" /><span className="grow">{ctx.source.name}</span>
              <span className="small muted">{dash.data?.applications.SOURCE?.repositories ?? 0} repo</span>
            </Link>
          )}
          {ctx.target && (
            <Link to="setup" className="sb-app">
              <SideMark side="A" /><span className="grow">{ctx.target.name}</span>
              <span className="small muted">{dash.data?.applications.TARGET?.repositories ?? 0} repo</span>
            </Link>
          )}
        </div>

        {dash.data?.running_analysis && (
          <div className="sb-running" role="status"><Icon name="progress" size={16} stroke={2.4} className="spin" /> Analysis in progress</div>
        )}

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
      </aside>

      <main className="workspace">
        <header className="topbar">
          <span className="crumbs">
            <span className="muted">{project.data?.name ?? 'Project'}</span>
            <span aria-hidden className="crumb-sep">/</span>
            <span className="crumb-current">{crumb}</span>
          </span>
          <form className="top-search" role="search" onSubmit={search}>
            <Icon name="search" size={16} />
            <label className="sr-only" htmlFor="top-q">Search features</label>
            <input id="top-q" name="q" type="search" placeholder="Search features" />
          </form>
        </header>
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
