import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading } from '../components/ui';
import { Icon, MipMark } from '../components/icons';
import { fmtDate, pct, RUN_STATUS_LABEL } from '../labels';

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
  const demoButton = (primary: boolean) => (
    <button type="button" className={`btn ${primary ? 'primary' : ''}`} onClick={loadDemo} disabled={demoLoading}>
      {demoLoading ? <><Icon name="progress" size={16} stroke={2.4} className="spin" /> Przygotowuję demo…</> : 'Załaduj dane demonstracyjne'}
    </button>
  );
  return (
    <div className="page-solo">
      <header className="solo-head">
        <div className="brand"><MipMark /><span>Migration Intelligence Platform</span></div>
        <h1>Co z aplikacji B jest już w A?</h1>
        <p className="lead" style={{ margin: 0 }}>
          Katalog funkcjonalności, mapowanie B → A, luki i weryfikacja testami — z dowodami w kodzie przy każdym ustaleniu.
        </p>
      </header>
      <section>
        <div className="row-between">
          <h2>Projekty migracyjne</h2>
          <div className="row-wrap">
            {data && data.length > 0 && !demo.data?.project_id && demoButton(false)}
            <Link className="btn primary" to="/projects/new">Nowy projekt <Icon name="plus" size={16} /></Link>
          </div>
        </div>
        <ErrorNote error={error} />
        {demoError && <div className="note error" role="alert">{demoError}</div>}
        {loading && !data && <Loading />}
        {data && data.length === 0 && (
          <Empty title="Nie masz jeszcze projektu">
            <p>Chcesz najpierw zobaczyć, jak to działa? Dane demonstracyjne to przykładowa migracja na repozytoriach
              dołączonych do MIP: 11 mikroserwisów, dwie analizy, decyzje recenzenta i uruchomione testy. Nie trzeba
              podawać własnych repozytoriów ani klucza API.</p>
            <div className="row-wrap">
              {demoButton(true)}
              <Link className="btn" to="/projects/new">Utwórz własny projekt</Link>
            </div>
          </Empty>
        )}
        <ul className="project-list">
          {data?.map((p) => (
            <li key={p.id}>
              <Link to={`/p/${p.id}`} className="project-row">
                <MipMark size={42} />
                <div className="pr-main">
                  <strong>{p.name}</strong>
                  {p.description && <span className="muted">{p.description}</span>}
                </div>
                <div className="pr-stat"><span className="num">{p.repositories}</span><span className="muted small">repozytoriów</span></div>
                <div className="pr-stat"><span className="num">{p.source_features}</span><span className="muted small">funkcjonalności B</span></div>
                <div className="pr-progress">
                  <div className="meter"><span style={{ width: pct(p.progress ?? 0) }} /></div>
                  <span className="small">{p.progress == null ? 'Brak analizy' : `${pct(p.progress)} przeniesione`}</span>
                </div>
                <div className="pr-stat right">
                  <span className="small">{p.last_analysis_status ? RUN_STATUS_LABEL[p.last_analysis_status] : '—'}</span>
                  <span className="muted small">{fmtDate(p.last_analysis_at)}</span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
