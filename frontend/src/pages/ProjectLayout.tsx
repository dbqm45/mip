import { FormEvent, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate, useOutletContext, useParams } from 'react-router-dom';
import { api, Application, Dashboard, getUser, setUser } from '../api';
import { useAsync } from '../hooks';
import { ErrorNote, SideMark } from '../components/ui';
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

const NAV: { to: string; label: string; icon: IconName }[] = [
  { to: '', label: 'Przegląd', icon: 'overview' },
  { to: 'mapping', label: 'Mapowanie', icon: 'mapping' },
  { to: 'features', label: 'Funkcjonalności', icon: 'features' },
  { to: 'gaps', label: 'Luki', icon: 'gaps' },
  { to: 'backlog', label: 'Backlog migracji', icon: 'backlog' },
  { to: 'verification', label: 'Weryfikacja', icon: 'verification' },
  { to: 'history', label: 'Historia analiz', icon: 'history' },
];

export function ProjectLayout() {
  const { projectId = '' } = useParams();
  const project = useAsync(() => api.project(projectId), [projectId]);
  const apps = useAsync(() => api.applications(projectId), [projectId]);
  const dash = useAsync(() => api.dashboard(projectId), [projectId], 3000);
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
    refresh: () => { dash.reload(); apps.reload(); },
  };
  const k = dash.data?.kpi;
  const counts: Record<string, number | undefined> = { mapping: k?.review_pending, gaps: k?.open_gaps };
  const section = loc.pathname.split('/')[3] ?? '';
  const crumb = section === 'setup' ? 'Aplikacje i repozytoria' : NAV.find((n) => n.to === section)?.label ?? 'Przegląd';

  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = new FormData(e.currentTarget).get('q')?.toString().trim();
    nav(q ? `mapping?q=${encodeURIComponent(q)}` : 'mapping');
  };

  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Menu projektu">
        <Link to="/" className="sb-switch" aria-label={`Projekt ${project.data?.name ?? ''}. Zmień projekt`}>
          <MipMark />
          <span className="sb-switch-text">
            <strong>{project.data?.name ?? '…'}</strong>
            <span>MIP · migracja B → A</span>
          </span>
          <Icon name="chevronDown" size={16} className="muted" />
        </Link>

        <nav className="sb-nav" aria-label="Widoki">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === ''} className={({ isActive }) => (isActive ? 'active' : '')}>
              <Icon name={n.icon} size={20} />
              <span className="grow">{n.label}</span>
              {!!counts[n.to] && <span className="count" aria-label={`${counts[n.to]} do zrobienia`}>{counts[n.to]}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="sb-sep" role="separator" />

        <div className="sb-apps">
          <div className="sb-apps-head">
            <span>Aplikacje</span>
            <Link to="setup" className="small muted">Zarządzaj ›</Link>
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
          <div className="sb-running" role="status"><Icon name="progress" size={16} stroke={2.4} className="spin" /> Analiza w toku</div>
        )}

        <label className="sb-user">
          <span className="avatar" aria-hidden>{(user.trim()[0] ?? '?').toUpperCase()}</span>
          <span className="sb-user-text">
            <span className="small muted">Recenzent</span>
            <input value={user} placeholder="Twoje imię lub login" onChange={(e) => { setU(e.target.value); setUser(e.target.value); }} />
          </span>
        </label>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <button type="button" className="icon-btn ghost" aria-label="Wstecz" onClick={() => nav(-1)}><Icon name="back" /></button>
          <button type="button" className="icon-btn ghost" aria-label="Dalej" onClick={() => nav(1)}><Icon name="forward" /></button>
          <span className="crumbs">
            <span className="muted">{project.data?.name ?? 'Projekt'}</span>
            <span aria-hidden className="crumb-sep">/</span>
            <span className="crumb-current">{crumb}</span>
          </span>
          <form className="top-search" role="search" onSubmit={search}>
            <Icon name="search" size={16} />
            <label className="sr-only" htmlFor="top-q">Szukaj funkcjonalności</label>
            <input id="top-q" name="q" type="search" placeholder="Szukaj funkcjonalności" />
          </form>
        </header>
        <div className="workspace-body">
          <ErrorNote error={project.error} />
          <Outlet context={ctx} />
        </div>
      </main>
    </div>
  );
}
