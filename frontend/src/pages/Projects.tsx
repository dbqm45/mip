import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { DataList, Empty, ErrorNote, Loading, PageHeader, Pill, RowMain, Section } from '../components/ui';
import { Icon, MipMark } from '../components/icons';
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
    <div className="page-solo">
      <PageHeader
        hero
        eyebrow={<div className="brand"><MipMark /><span>Migration Intelligence Platform</span></div>}
        title="What from application B is already in A?"
        subtitle="Feature catalog, B → A mapping, gaps and test verification — with code evidence for every finding."
      />
      <Section title="Migration projects" count={data?.length}
               actions={<>
                 {data && data.length > 0 && !demo.data?.project_id && demoButton(false)}
                 <Link className="btn" to="/activity"><Icon name="history" size={16} />Activity</Link>
                 <Link className="btn primary" to="/projects/new"><Icon name="plus" size={16} />New project</Link>
               </>}>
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
          <DataList
            label="Migration projects"
            columns={[
              { label: 'Project', width: 'minmax(0, 1fr)' }, { label: 'Repositories', width: '110px' },
              { label: 'Features in B', width: '110px' }, { label: 'Progress', width: '200px' },
              { label: 'Last analysis', width: '170px', end: true },
            ]}
            rows={data}
            rowKey={(p) => p.id}
            onOpen={(p) => nav(`/p/${p.id}`)}
            rowTitle={() => 'Open the project'}
            cells={(p) => [
              <RowMain lead={<MipMark size={36} />} title={p.name} meta={p.config?.closed ? 'Closed: the migration is over' : (p.description ?? undefined)} />,
              <span>{p.repositories}</span>,
              <span>{p.source_features}</span>,
              <div className="pr-progress">
                <div className="meter"><span style={{ width: pct(p.progress ?? 0) }} /></div>
                <span className="small muted">{p.progress == null ? 'No analysis' : `${pct(p.progress)} migrated`}</span>
              </div>,
              <div className="pr-when">
                {p.last_analysis_status ? <Pill kind="run" value={p.last_analysis_status} /> : <span className="small muted">No analysis</span>}
                {p.last_analysis_at && <span className="muted small">{fmtDate(p.last_analysis_at)}</span>}
              </div>,
            ]}
          />
        )}
      </Section>
    </div>
  );
}
