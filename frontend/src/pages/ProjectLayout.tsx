import { useState } from 'react';
import { Link, NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom';
import { api, Application, Dashboard, getUser, setUser } from '../api';
import { useAsync } from '../hooks';
import { ErrorNote, SideMark } from '../components/ui';

export interface ProjectCtx {
  projectId: string;
  apps: Application[];
  source?: Application;
  target?: Application;
  dashboard?: Dashboard;
  refresh: () => void;
}

export const useProject = () => useOutletContext<ProjectCtx>();

const NAV: [string, string][] = [
  ['', 'Przegląd'],
  ['mapping', 'Mapowanie B → A'],
  ['features', 'Katalog funkcjonalności'],
  ['gaps', 'Luki'],
  ['backlog', 'Backlog migracji'],
  ['verification', 'Weryfikacja'],
  ['history', 'Historia analiz'],
  ['setup', 'Aplikacje i repozytoria'],
];

export function ProjectLayout() {
  const { projectId = '' } = useParams();
  const project = useAsync(() => api.project(projectId), [projectId]);
  const apps = useAsync(() => api.applications(projectId), [projectId]);
  const running = (d?: Dashboard) => !!d?.running_analysis;
  const dash = useAsync(() => api.dashboard(projectId), [projectId], 3000);
  const [user, setU] = useState(getUser());

  const list = apps.data ?? [];
  const ctx: ProjectCtx = {
    projectId,
    apps: list,
    source: list.find((a) => a.role === 'SOURCE'),
    target: list.find((a) => a.role === 'TARGET'),
    dashboard: dash.data,
    refresh: () => { dash.reload(); apps.reload(); },
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <Link to="/" className="brand">
          <span className="brand-mark" aria-hidden><span className="bm-b">B</span><span className="bm-arrow" /><span className="bm-a">A</span></span>
          <span>MIP</span>
        </Link>
        <div className="sb-project">
          <span className="muted small">Projekt</span>
          <strong>{project.data?.name ?? '…'}</strong>
          <div className="sb-apps">
            {ctx.source && <span><SideMark side="B" /> {ctx.source.name}</span>}
            {ctx.target && <span><SideMark side="A" /> {ctx.target.name}</span>}
          </div>
        </div>
        <nav className="sb-nav">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === ''} className={({ isActive }) => (isActive ? 'active' : '')}>
              {label}
              {to === 'mapping' && !!dash.data?.kpi?.review_pending && <span className="count">{dash.data.kpi.review_pending}</span>}
            </NavLink>
          ))}
        </nav>
        {running(dash.data) && <div className="sb-running"><span className="pulse" /> Analiza w toku</div>}
        <label className="sb-user field">
          <span className="small muted">Recenzent</span>
          <input value={user} placeholder="Twoje imię lub login" onChange={(e) => { setU(e.target.value); setUser(e.target.value); }} />
        </label>
      </aside>
      <main className="content">
        <ErrorNote error={project.error} />
        <Outlet context={ctx} />
      </main>
    </div>
  );
}
