import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, Decision, Mapping, MappingDetail } from '../api';
import { useAsync } from '../hooks';
import {
  Confidence, CoverageLegend, CoverageStrip, Drawer, Empty, ErrorNote, EvidenceList, Loading, Pager, Select,
  SideMark, StatusBadge, Tag,
} from '../components/ui';
import {
  COVERAGE_LABEL, DECISION_LABEL, DIMENSIONS, DIMENSION_LABEL, fmtDate, fmtTokens, fmtUsd, RELATION_LABEL, REVIEW_LABEL, SEVERITY_LABEL,
  STATUS_LABEL,
} from '../labels';

const METHOD_LABEL: Record<string, string> = {
  heuristic: 'heurystyka', llm: 'ocena LLM', heuristic_fallback: 'heurystyka (LLM niedostępny)',
};
import { useProject } from './ProjectLayout';
import { Icon } from '../components/icons';

const LIMIT = 50;

export function MappingPage() {
  const { projectId, dashboard, refresh } = useProject();
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const review = params.get('review') === '1';
  const capability = params.get('capability') ?? '';
  const status = params.get('status') ?? '';
  const q = params.get('q') ?? '';
  const openId = params.get('open');

  const caps = useAsync(() => api.capabilities(projectId), [projectId]);
  const list = useAsync(
    () => api.mappings(projectId, {
      review_status: review ? 'PENDING,NEEDS_REVIEW' : undefined, capability: capability || undefined,
      feature_status: status || undefined, q: q || undefined, page, limit: LIMIT,
    }),
    [projectId, review, capability, status, q, page, dashboard?.latest_analysis?.id],
  );

  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
    setPage(1);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Mapowanie B → A</h1>
          <p className="muted">Każda funkcjonalność aplikacji B z odpowiednikami w A i pokryciem w każdym wymiarze.</p>
        </div>
        <CoverageLegend />
      </header>

      <div className="filters">
        <label className="check toggle">
          <input type="checkbox" checked={review} onChange={(e) => setParam('review', e.target.checked ? '1' : null)} />
          Tylko czekające na decyzję
        </label>
        <Select label="Obszar" value={capability} onChange={(v) => setParam('capability', v)}
                options={[['', 'Wszystkie'], ...(caps.data ?? []).map((c): [string, string] => [c, c])]} />
        <Select label="Status" value={status} onChange={(v) => setParam('status', v)}
                options={[['', 'Wszystkie'], ...Object.entries(STATUS_LABEL).filter(([k]) => k !== 'IDENTIFIED')]} />
        <label className="field inline grow">
          <span>Szukaj</span>
          <input type="search" defaultValue={q} placeholder="np. eksport"
                 onKeyDown={(e) => e.key === 'Enter' && setParam('q', (e.target as HTMLInputElement).value)}
                 onBlur={(e) => e.target.value !== q && setParam('q', e.target.value)} />
        </label>
      </div>

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && list.data.items.length === 0 && (
        <Empty title={dashboard?.latest_analysis ? 'Nic nie pasuje do filtrów' : 'Brak wyników analizy'}>
          <p>{dashboard?.latest_analysis ? 'Zmień lub wyczyść filtry.' : 'Uruchom analizę na stronie przeglądu.'}</p>
        </Empty>
      )}

      {!!list.data?.items.length && (
        <div className="map-table" role="table" aria-label="Mapowania funkcjonalności">
          <div className="map-row map-head" role="row">
            <span role="columnheader"><SideMark side="B" /> Funkcjonalność źródłowa</span>
            <span role="columnheader">Relacja</span>
            <span role="columnheader"><SideMark side="A" /> Odpowiednik w A</span>
            <span role="columnheader" className="strip-head">
              {DIMENSIONS.map((d) => <span key={d} title={DIMENSION_LABEL[d]}>{DIMENSION_LABEL[d].slice(0, 3)}</span>)}
            </span>
            <span role="columnheader">Status</span>
          </div>
          {list.data.items.map((m) => <MappingRow key={m.id} m={m} onOpen={() => setParam('open', m.id)} />)}
        </div>
      )}
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}

      <MappingDrawer id={openId} onClose={() => setParam('open', null)}
                     onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}

function MappingRow({ m, onOpen }: { m: Mapping; onOpen: () => void }) {
  const pending = m.review_status === 'PENDING' || m.review_status === 'NEEDS_REVIEW';
  return (
    <button className="map-row" role="row" onClick={onOpen}>
      <span role="cell" className="map-src">
        <strong>{m.source_feature.name}</strong>
        <span className="small muted">
          {m.source_feature.business_capability}
          {m.method === 'llm' && (m.llm_usage?.model === 'demo-mock'
            ? <> · <span className="method-llm" title="Symulacja oceny modelu w danych demonstracyjnych, bez wywołania API">symulacja AI</span></>
            : <> · <span className="method-llm" title="Równoważność oceniona przez Claude na podstawie kodu">ocena AI</span></>)}
          {m.method === 'heuristic_fallback' && <> · <span className="method-fallback" title="Analiza LLM nie powiodła się — wynik heurystyczny">bez LLM</span></>}
          {m.findings.length > 0 && <> · {m.findings.length} różn.</>}
        </span>
      </span>
      <span role="cell"><Tag tone={m.relation_type === 'NO_EQUIVALENT' ? 'bad' : 'neutral'}>{RELATION_LABEL[m.relation_type]}</Tag></span>
      <span role="cell" className="map-tgt">
        {m.candidates.length
          ? m.candidates.map((c) => <span key={c.feature.id}>{c.feature.name}</span>)
          : <span className="muted">—</span>}
        {m.relation_type !== 'NO_EQUIVALENT' && <Confidence value={m.confidence} />}
      </span>
      <span role="cell"><CoverageStrip coverage={m.coverage} compact /></span>
      <span role="cell" className="map-status">
        <StatusBadge status={m.source_feature.status} />
        {pending && <span className="small review-flag">{REVIEW_LABEL[m.review_status]} ›</span>}
      </span>
    </button>
  );
}

const DECISIONS: Decision[] = ['ACCEPT_MAPPING', 'REJECT_MAPPING', 'DIFFERENT_BY_DESIGN', 'NEEDS_REVIEW'];

function MappingDrawer({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const [detail, setDetail] = useState<MappingDetail>();
  const [error, setError] = useState<string>();
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setDetail(undefined); setError(undefined); setComment('');
    if (id) api.mapping(id).then(setDetail).catch((e) => setError(e.message));
  }, [id]);

  const decide = async (decision: Decision) => {
    if (!id) return;
    setBusy(true); setError(undefined);
    try {
      const d = await api.review(id, { decision, comment: comment || undefined });
      setDetail(d); setComment(''); onChanged();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };

  return (
    <Drawer open={!!id} onClose={onClose} wide title={detail ? detail.source_feature.name : 'Mapowanie'}>
      {!detail && !error && <Loading />}
      {error && <div className="note error" role="alert">{error}</div>}
      {detail && (
        <div className="stack">
          <div className="row-wrap">
            <StatusBadge status={detail.source_feature.status} />
            <Tag>{RELATION_LABEL[detail.relation_type]}</Tag>
            <Tag tone={detail.review_required ? 'warn' : 'neutral'}>{REVIEW_LABEL[detail.review_status]}</Tag>
            {detail.relation_type !== 'NO_EQUIVALENT' && <Confidence value={detail.confidence} />}
            <Tag tone={detail.method === 'llm' ? 'ai' : detail.method === 'heuristic_fallback' ? 'warn' : 'neutral'}>{detail.llm_usage?.model === 'demo-mock' ? 'symulacja LLM (demo)' : METHOD_LABEL[detail.method ?? 'heuristic']}</Tag>
            {detail.llm_usage && (
              <span className="small muted" title={`wejście ${detail.llm_usage.input_tokens}, z cache ${detail.llm_usage.cache_read_input_tokens}, zapis cache ${detail.llm_usage.cache_creation_input_tokens}, wyjście ${detail.llm_usage.output_tokens}`}>
                {fmtTokens(detail.llm_usage.total_tokens)} tokenów · {fmtUsd(detail.llm_usage.cost_usd)} · {detail.llm_usage.model}
              </span>
            )}
          </div>

          <section className="bridge">
            <div className="bridge-side bridge-B">
              <h3><SideMark side="B" /> {detail.source_feature.name}</h3>
              <span className="small muted mono">{detail.source_feature.key}</span>
            </div>
            <div className="bridge-mid" aria-hidden />
            <div className="bridge-side bridge-A">
              {detail.candidates.length ? detail.candidates.map((c) => (
                <div key={c.feature.id} className="cand">
                  <h3><SideMark side="A" /> {c.feature.name}</h3>
                  <span className="small muted">{c.reason}</span>
                </div>
              )) : <h3 className="muted">Brak odpowiednika w A</h3>}
            </div>
          </section>

          <section>
            <h3>Pokrycie wymiarów</h3>
            <table className="cov-table">
              <tbody>
                {DIMENSIONS.filter((d) => detail.coverage[d]).map((d) => (
                  <tr key={d}>
                    <th scope="row">{DIMENSION_LABEL[d]}</th>
                    <td><span className={`cell cv-${detail.coverage[d]} legend-swatch`} /> {COVERAGE_LABEL[detail.coverage[d]]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {detail.open_gaps > 0 && <p className="small">Otwarte luki dla tej funkcjonalności: <strong>{detail.open_gaps}</strong>.</p>}
          </section>

          {detail.findings.length > 0 && (
            <section>
              <div className="ai-head"><Icon name="sparkle" size={20} /><h3>Różnice w zachowaniu wykryte w kodzie</h3></div>
              <p className="small muted">Propozycje modelu, każda z odwołaniem do kodu B (i A). Zweryfikuj przed decyzją.</p>
              <ul className="findings">
                {detail.findings.map((f, i) => (
                  <li key={i}>
                    <span className={`sev-pill sev-${f.severity}`}>{SEVERITY_LABEL[f.severity]}</span>
                    <div>
                      <strong>{DIMENSION_LABEL[f.dimension]}:</strong> {f.description}
                      {f.intentional_difference_suspected && <Tag tone="warn">możliwa świadoma różnica</Tag>}
                      <div className="ev-meta">
                        <code className="path">B: {f.source_path}{f.source_line ? `:${f.source_line}` : ''}</code>
                        {f.target_path && <code className="path">A: {f.target_path}{f.target_line ? `:${f.target_line}` : ''}</code>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="panel review-box">
            <h3>Decyzja</h3>
            <p className="small muted">Decyzja jest zapisywana w historii i przenoszona do kolejnych analiz. „Świadoma różnica” wymaga uzasadnienia.</p>
            <textarea rows={2} placeholder="Komentarz, np. potwierdzone z właścicielem domeny" value={comment}
                      onChange={(e) => setComment(e.target.value)} />
            <div className="row-wrap">
              {DECISIONS.map((d) => (
                <button key={d} className={`btn ${d === 'ACCEPT_MAPPING' ? 'primary' : d === 'REJECT_MAPPING' ? 'danger' : 'ghost'}`}
                        disabled={busy} onClick={() => decide(d)}>{DECISION_LABEL[d]}</button>
              ))}
            </div>
            {detail.decisions.length > 0 && (
              <ol className="timeline">
                {detail.decisions.map((d) => (
                  <li key={d.id}>
                    <strong>{DECISION_LABEL[d.decision]}</strong> · {d.reviewer} · <span className="muted">{fmtDate(d.created_at)}</span>
                    {d.comment && <p>{d.comment}</p>}
                  </li>
                ))}
              </ol>
            )}
          </section>

          {detail.rationale && (
            <section>
              <h3>Uzasadnienie analizy</h3>
              <p className="small">{detail.rationale}</p>
            </section>
          )}

          <section className="two-sides">
            <div>
              <h3><SideMark side="B" /> Dowody w B</h3>
              <EvidenceList items={detail.source_evidence} />
            </div>
            <div>
              <h3><SideMark side="A" /> Dowody w A</h3>
              {Object.values(detail.target_evidence).flat().length
                ? <EvidenceList items={Object.values(detail.target_evidence).flat()} />
                : <p className="muted">Brak — nie znaleziono implementacji w A.</p>}
            </div>
          </section>
        </div>
      )}
    </Drawer>
  );
}
