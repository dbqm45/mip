import { Fragment, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ProjectSummary } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading, PageHeader, Pill, SideMark, StateKey, StatusBar } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, pct } from '../labels';

export function ProjectsPage() {
  const { data, error, loading, reload } = useAsync(() => api.projects(), []);
  const demo = useAsync(() => api.demo(), []);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState<string>();
  const nav = useNavigate();

  // while the demo is being built, poll until its project appears, then open it
  useEffect(() => {
    if (!demoBusy && !demo.data?.loading) return;
    const t = setInterval(async () => {
      try {
        const s = await api.demo();
        if (s.project_id && !s.loading) {
          clearInterval(t);
          setDemoBusy(false);
          reload();
          nav(`/p/${s.project_id}`);
        }
      } catch (e) { setDemoError((e as Error).message); }
    }, 1200);
    return () => clearInterval(t);
  }, [demoBusy, demo.data?.loading, nav, reload]);

  const loadDemo = async () => {
    setDemoError(undefined);
    try {
      const s = await api.loadDemo();
      if (s.project_id) nav(`/p/${s.project_id}`);
      else setDemoBusy(true);
    } catch (e) { setDemoError((e as Error).message); }
  };
  const demoLoading = demoBusy || !!demo.data?.loading;
  // a shared server can switch the demo data off (MIP_ENABLE_DEMO=false)
  const demoEnabled = demo.data?.enabled !== false;
  const demoButton = (primary: boolean) => !demoEnabled ? null : (
    <button type="button" className={`btn ${primary ? 'primary' : ''}`} onClick={loadDemo} disabled={demoLoading}>
      {demoLoading ? <><Icon name="progress" size={16} stroke={2.4} className="spin" /> Preparing demo…</> : 'Load demo data'}
    </button>
  );
  return (
    <div className="page">
      <PageHeader
        title="Projects"
        subtitle="One project per migration: what the legacy application does, and how much of it the new one already covers."
        actions={<>
          {data && data.length > 0 && !demo.data?.project_id && demoButton(false)}
          <Link className="btn primary" to="/projects/new"><Icon name="plus" size={16} />New project</Link>
        </>}
      />
      <ErrorNote error={error} />
      {demoError && <div className="note error" role="alert">{demoError}</div>}
      {loading && !data && <Loading />}
      {data && data.length === 0 && (
        <Empty icon="repo" title="You don't have a project yet">
          {demoEnabled
            ? <p>Want to see how it works first? The demo data is a sample migration on repositories
              bundled with MIP: 11 microservices, two analyses, reviewer decisions and executed tests. You don't need to
              provide your own repositories or an API key.</p>
            : <p>Connect the repositories of the source and the target application to start.</p>}
          <div className="row-wrap">
            {demoButton(true)}
            <Link className="btn" to="/projects/new">Create your own project</Link>
          </div>
        </Empty>
      )}
      {!!data?.length && (
        <div className="project-list">
          {data.map((p) => <ProjectCard key={p.id} project={p} />)}
          <Link to="/projects/new" className="add-card"><Icon name="plus" size={18} />Start another migration</Link>
        </div>
      )}
    </div>
  );
}

/** One migration: the two applications, how much of B looks covered in A, and what waits for a person. */
function ProjectCard({ project: p }: { project: ProjectSummary }) {
  const dash = useAsync(() => api.dashboard(p.id), [p.id]);
  const queue = useAsync(() => api.decisionQueue(p.id), [p.id]);
  const d = dash.data;
  const dist = d?.status_distribution ?? {};
  const covered = (dist.FUNCTIONALLY_VERIFIED ?? 0) + (dist.IMPLEMENTED ?? 0);
  const pairs = queue.data?.counts.mapping;
  const apps = (['SOURCE', 'TARGET'] as const).map((role) => ({ role, side: role === 'SOURCE' ? 'B' as const : 'A' as const, app: d?.applications[role] }));
  return (
    <section className="panel project-card" aria-labelledby={`pc-${p.id}`}>
      <div className="project-card-top">
        <div className="grow">
          <h2 id={`pc-${p.id}`}>{p.name}</h2>
          {!!p.config?.closed && <p className="small muted">Closed: the migration is over</p>}
          <div className="project-apps">
            {apps.map(({ role, side, app }, i) => (
              <Fragment key={role}>
                {i > 0 && <span className="project-apps-link" aria-hidden><span className="ov-dots" /><Icon name="forward" size={14} /></span>}
                <span className="project-app">
                  <SideMark side={side} />
                  <span className="strong">{app?.name ?? (side === 'B' ? 'Source' : 'Target')}</span>
                  {app && <span className="muted">{app.repositories} {app.repositories === 1 ? 'repository' : 'repositories'}</span>}
                </span>
              </Fragment>
            ))}
          </div>
        </div>
        <Link className="btn primary" to={`/p/${p.id}`}>Open project<Icon name="arrow" size={16} /></Link>
      </div>
      {d?.kpi ? (
        <div className="project-card-parity">
          <div className="project-card-figure">
            <span className="strong">{covered} of {d.kpi.source_features} features of B look covered in A</span>
            <span className="small muted">Migration progress {pct(d.kpi.progress)}</span>
          </div>
          <StatusBar dist={dist} label="Features of B" />
          <StateKey dist={dist} />
        </div>
      ) : (
        <p className="muted project-card-parity">{d?.running_analysis ? 'Analysis in progress: the results appear when it ends.' : 'No analysis yet: open the project to run one.'}</p>
      )}
      <div className="project-card-foot">
        {p.last_analysis_at
          ? <span className="row-wrap"><Icon name="clock" size={14} />Last analysis {fmtDate(p.last_analysis_at)}</span>
          : <span>No analysis yet</span>}
        {pairs != null && <span><strong>{pairs}</strong> {pairs === 1 ? 'pair' : 'pairs'} to check</span>}
        {d?.kpi && <span><strong>{d.kpi.open_gaps}</strong> open {d.kpi.open_gaps === 1 ? 'gap' : 'gaps'}</span>}
        {p.last_analysis_status && p.last_analysis_status !== 'COMPLETED' && <Pill kind="run" value={p.last_analysis_status} />}
      </div>
    </section>
  );
}
