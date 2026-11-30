import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading } from '../components/ui';
import { RunsTable } from './Features';
import { useProject } from './ProjectLayout';

export function VerificationPage() {
  const { projectId } = useProject();
  const runs = useAsync(() => api.projectVerifications(projectId), [projectId], 5000);
  const counts = (runs.data ?? []).reduce<Record<string, number>>((a, r) => ({ ...a, [r.result]: (a[r.result] ?? 0) + 1 }), {});
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Weryfikacja</h1>
          <p className="muted">
            Wyniki rzeczywiście uruchomionych testów w aplikacji A. AI może je interpretować, ale ich nie zastępuje.
            Test uruchomisz z karty funkcjonalności w <Link className="link" to="../features?side=A">katalogu</Link>.
          </p>
        </div>
      </header>
      {runs.data && runs.data.length > 0 && (
        <div className="ov-facts">
          <div><span className="muted small">Zaliczone</span><strong className="res-PASSED">{counts.PASSED ?? 0}</strong></div>
          <div><span className="muted small">Niezaliczone</span><strong className="res-FAILED">{counts.FAILED ?? 0}</strong></div>
          <div><span className="muted small">Błędy wykonania</span><strong>{counts.ERROR ?? 0}</strong></div>
          <div><span className="muted small">W toku</span><strong>{(counts.RUNNING ?? 0) + (counts.QUEUED ?? 0)}</strong></div>
        </div>
      )}
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && (
        <Empty title="Nie uruchomiono jeszcze żadnej weryfikacji">
          <p>Otwórz funkcjonalność aplikacji A i uruchom test, np. <code>pytest tests/test_accounts.py</code>.</p>
        </Empty>
      )}
      {!!runs.data?.length && <section className="table-box"><RunsTable runs={runs.data} withFeature /></section>}
    </div>
  );
}
