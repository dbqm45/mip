import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading } from '../components/ui';
import { Icon, MipMark } from '../components/icons';
import { fmtDate, pct, RUN_STATUS_LABEL } from '../labels';

export function ProjectsPage() {
  const { data, error, loading } = useAsync(() => api.projects(), []);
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
          <Link className="btn primary" to="/projects/new">Nowy projekt <Icon name="plus" size={16} /></Link>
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
