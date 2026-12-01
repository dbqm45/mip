import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, MappingProvider } from '../api';
import { useAsync } from '../hooks';
import { CoverageLegend, Empty, StatusBar, StatusBadge } from '../components/ui';
import {
  DIMENSIONS, DIMENSION_LABEL, fmtDate, fmtTokens, fmtUsd, pct, SEVERITY_LABEL, shortSha, STATUS_HINT, STATUS_LABEL, STATUS_ORDER,
} from '../labels';
import { useProject } from './ProjectLayout';
import { Icon } from '../components/icons';
import { SCOPES } from './NewProject';

export function RunAnalysisButton({ label = 'Uruchom analizę' }: { label?: string }) {
  const { projectId, source, target, dashboard, refresh } = useProject();
  const [error, setError] = useState<string>();
  const [provider, setProvider] = useState<MappingProvider>(() => {
    try { return (localStorage.getItem('mip.provider') as MappingProvider) || 'heuristic'; } catch { return 'heuristic'; }
  });
  const choose = (p: MappingProvider) => {
    setProvider(p);
    try { localStorage.setItem('mip.provider', p); } catch { /* storage unavailable */ }
  };
  const running = !!dashboard?.running_analysis;
  const start = async () => {
    if (!source || !target) return;
    setError(undefined);
    try {
      await api.startAnalysis(projectId, {
        source_application_id: source.id, target_application_id: target.id, analysis_scope: SCOPES.map((s) => s[0]),
        mapping_provider: provider,
      });
      refresh();
    } catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="run-btn">
      <select aria-label="Sposób mapowania" value={provider} onChange={(e) => choose(e.target.value as MappingProvider)}
              title="Heurystyka porównuje nazwy; Claude czyta kod obu stron i ocenia równoważność zachowania">
        <option value="heuristic">Mapowanie: heurystyka</option>
        <option value="anthropic">Mapowanie: Claude (LLM)</option>
        <option value="demo">Mapowanie: symulacja LLM (demo)</option>
      </select>
      <button className="btn primary" onClick={start} disabled={running || !source || !target}>
        {running ? 'Analiza w toku…' : label}
        {!running && <Icon name="play" size={14} />}
      </button>
      {error && <span className="note error inline">{error}</span>}
    </div>
  );
}

export function OverviewPage() {
  const { projectId, dashboard: d } = useProject();
  const review = useAsync(
    () => api.mappings(projectId, { review_status: 'PENDING,NEEDS_REVIEW', limit: 6 }),
    [projectId, d?.latest_analysis?.id, d?.kpi?.review_pending],
  );

  if (!d) return <div className="loading">Wczytywanie…</div>;

  if (!d.kpi) {
    return (
      <div className="page">
        <h1>Przegląd migracji</h1>
        {d.last_failed_analysis && (
          <div className="note error">Ostatnia analiza zakończyła się błędem: {d.last_failed_analysis.error}</div>
        )}
        <Empty title={d.running_analysis ? 'Analiza jest w toku' : 'Brak wyników analizy'}>
          <p>{d.running_analysis
            ? 'Skanujemy repozytoria i budujemy katalog funkcjonalności. Wyniki pojawią się tu automatycznie.'
            : 'Uruchom analizę, aby zbudować katalog funkcjonalności B, znaleźć odpowiedniki w A i wskazać luki.'}</p>
          {!d.running_analysis && <RunAnalysisButton />}
          <p className="small muted">Repozytoria aplikacji skonfigurujesz w zakładce <Link to="setup">Aplikacje i repozytoria</Link>.</p>
        </Empty>
      </div>
    );
  }

  const k = d.kpi;
  const dist = d.status_distribution ?? {};
  const moved = (dist.FUNCTIONALLY_VERIFIED ?? 0) + (dist.IMPLEMENTED ?? 0) + (dist.DIFFERENT_BY_DESIGN ?? 0);

  return (
    <div className="page">
      <header className="ov-hero">
        <div>
          <h1 className="ov-title">
            {moved} z {k.source_features} funkcjonalności aplikacji B ma pełny odpowiednik w A
          </h1>
          <p className="muted" style={{ margin: '6px 0 0' }}>
            {dist.FUNCTIONALLY_VERIFIED ?? 0} potwierdzonych testami, {dist.PARTIALLY_MIGRATED ?? 0} częściowo przeniesionych,{' '}
            {dist.NOT_STARTED ?? 0} bez odpowiednika. Postęp ważony: <strong>{pct(k.progress)}</strong>.
          </p>
        </div>
        <RunAnalysisButton label="Analizuj ponownie" />
      </header>

      <section className="ov-statusbar" aria-label="Rozkład statusów migracji">
        <StatusBar dist={dist} />
        <ul className="status-legend">
          {STATUS_ORDER.filter((s) => dist[s]).map((s) => (
            <li key={s} title={STATUS_HINT[s]}>
              <span className={`swatch st-${s}`} />
              <span>{STATUS_LABEL[s]}</span>
              <strong>{dist[s]}</strong>
            </li>
          ))}
        </ul>
      </section>

      <div className="ov-grid">
        <section className="frame">
          <div className="fh">
            <span className="fh-title"><Icon name="wait" size={20} /><h2>Czeka na Twoją decyzję</h2></span>
            <Link to="mapping?review=1" className="link muted">Wszystkie ({k.review_pending}) ›</Link>
          </div>
          <div className="inner flush">
            {review.data?.items.length ? (
              <ul className="attention">
                {review.data.items.map((m) => (
                  <li key={m.id}>
                    <Link to={`mapping?open=${m.id}`}>
                      <span className="rnd"><Icon name="mapping" size={19} /></span>
                      <span className="att-main">
                        <span className="att-title">{m.source_feature.name}</span>
                        <span className="att-sub" style={{ display: 'block' }}>
                          → {m.candidates.map((c) => c.feature.name).join(', ') || 'brak odpowiednika'}
                          {m.method === 'llm' ? ' · ocena LLM' : ''}
                        </span>
                      </span>
                      <span className="btn ghost small">Zdecyduj</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted" style={{ padding: '14px 0' }}>Wszystkie niejednoznaczne mapowania mają decyzję.</p>
            )}
          </div>
        </section>

        <section className="frame">
          <div className="fh">
            <span className="fh-title"><Icon name="gaps" size={20} /><h2>Otwarte luki</h2></span>
            <Link to="gaps" className="link muted">{k.open_gaps} ›</Link>
          </div>
          <div className="inner">
            <div className="sev-row">
              {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => (
                <Link key={s} to={`gaps?severity=${s}`} className={`sev-box sev-${s}`}>
                  <span className="num">{d.gaps_by_severity?.[s] ?? 0}</span>
                  <span className="small muted">{SEVERITY_LABEL[s]}</span>
                </Link>
              ))}
            </div>
            <ul className="cat-list">
              {Object.entries(d.gaps_by_category ?? {}).sort((a, b) => b[1] - a[1]).map(([c, n]) => (
                <li key={c}><Link to={`gaps?category=${c}`}>{DIMENSION_LABEL[c] ?? c}</Link><span>{n}</span></li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      <section className="frame">
        <div className="fh">
          <h2>Postęp według obszarów biznesowych</h2>
          <span className="small muted">od najmniej zaawansowanych</span>
        </div>
        <div className="inner flush">
          <table className="cap-table">
            <tbody>
              {d.capabilities?.map((c) => (
                <tr key={c.name}>
                  <th scope="row"><Link to={`mapping?capability=${encodeURIComponent(c.name)}`}>{c.name}</Link></th>
                  <td className="cap-bar"><StatusBar dist={c.statuses} /></td>
                  <td className="num-cell">{pct(c.progress)}</td>
                  <td className="small muted">{c.features} funkcj.</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="frame">
        <div className="fh">
          <h2>Pokrycie według wymiarów</h2>
          <CoverageLegend />
        </div>
        <div className="inner">
          <div className="dim-grid">
            {DIMENSIONS.filter((dim) => d.coverage_by_dimension?.[dim]).map((dim) => {
              const c = d.coverage_by_dimension![dim];
              const total = c.FULL + c.PARTIAL + c.NONE;
              return (
                <div key={dim} className="dim-item">
                  <span className="dim-name">{DIMENSION_LABEL[dim]}</span>
                  <div className="dim-bar">
                    {(['FULL', 'PARTIAL', 'NONE'] as const).map((cv) => c[cv] ? (
                      <span key={cv} className={`cv-${cv}`} style={{ flexGrow: c[cv] }} title={`${cv}: ${c[cv]}`} />
                    ) : null)}
                  </div>
                  <span className="small muted">{c.FULL}/{total} pełne</span>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section className="ov-facts">
        <div><span className="muted small">Ustalenia z dowodami</span><strong>{pct(k.evidence_ratio)}</strong></div>
        <div><span className="muted small">Funkcjonalności w A</span><strong>{k.target_features}</strong></div>
        <div><span className="muted small">Rekomendacje</span><strong>{k.recommendations}</strong></div>
        {d.llm_usage && (
          <div title="Szacunek wg cennika API Anthropic, bez rabatów; suma wszystkich analiz z LLM w projekcie">
            <span className="muted small">Koszt LLM w projekcie</span>
            <strong>{fmtUsd(d.llm_usage.cost_usd)}</strong>
            <span className="small muted">
              {fmtTokens(d.llm_usage.total_tokens)} tokenów · {d.llm_usage.analyses} anal. · ostatnia {fmtUsd(d.llm_usage.last_analysis_cost_usd)}
            </span>
          </div>
        )}
        <div>
          <span className="muted small">Analiza z {fmtDate(d.latest_analysis?.finished_at)}</span>
          <span className="small mono">
            B: {d.latest_analysis?.source_commits.map(shortSha).join(', ')}<br />
            A: {d.latest_analysis?.target_commits.map(shortSha).join(', ')}
          </span>
        </div>
      </section>
      <p className="footnote">
        Status <StatusBadge status="FUNCTIONALLY_VERIFIED" /> nadaje wyłącznie pozytywny wynik testów uruchomionych na analizowanym
        snapshotcie A. AI proponuje mapowania i luki — decyzje w przypadkach niejednoznacznych podejmuje człowiek.
      </p>
    </div>
  );
}
