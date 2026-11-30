import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading } from '../components/ui';
import { fmtDate, pct, RUN_STATUS_LABEL } from '../labels';

export function ProjectsPage() {
  const { data, error, loading } = useAsync(() => api.projects(), []);
  return (
    <div className="page-solo">
      <header className="solo-head">
        <div className="brand big">
          <span className="brand-mark" aria-hidden><span className="bm-b">B</span><span className="bm-arrow" /><span className="bm-a">A</span></span>
          <span>Migration Intelligence Platform</span>
        </div>
        <p className="lead">
          Co z aplikacji B jest już w A, co działa, czego brakuje — i co trzeba zrobić, żeby migracja była kompletna.
        </p>
      </header>
      <section>
        <div className="row-between">
          <h1>Projekty migracyjne</h1>
          <Link className="btn primary" to="/projects/new">Nowy projekt</Link>
        </div>
        <ErrorNote error={error} />
        {loading && !data && <Loading />}
        {data && data.length === 0 && (
          <Empty title="Nie masz jeszcze projektu">
            <p>Utwórz projekt, dodaj repozytoria aplikacji B i A, a potem uruchom analizę.
              Projekt demonstracyjny założysz poleceniem <code>python -m mip.seed</code> w katalogu backendu.</p>
            <Link className="btn primary" to="/projects/new">Utwórz projekt</Link>
          </Empty>
        )}
        <ul className="project-list">
          {data?.map((p) => (
            <li key={p.id}>
              <Link to={`/p/${p.id}`} className="project-row">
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
