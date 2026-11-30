import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, GapDetail } from '../api';
import { useAsync } from '../hooks';
import { Drawer, Empty, ErrorNote, EvidenceList, Loading, Pager, Select, StatusBadge, Tag } from '../components/ui';
import { DIMENSION_LABEL, GAP_STATUS_LABEL, REC_STATUS_LABEL, SEVERITY_LABEL } from '../labels';
import { useProject } from './ProjectLayout';
import { Icon } from '../components/icons';

const LIMIT = 50;

export function GapsPage() {
  const { projectId, dashboard, refresh } = useProject();
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const f = (k: string) => params.get(k) ?? '';
  const status = params.has('status') ? f('status') : 'OPEN,IN_PROGRESS';
  const list = useAsync(
    () => api.gaps(projectId, { category: f('category') || undefined, severity: f('severity') || undefined,
      status: status || undefined, page, limit: LIMIT }),
    [projectId, f('category'), f('severity'), status, page, dashboard?.latest_analysis?.id],
  );
  const set = (k: string, v: string | null) => {
    const n = new URLSearchParams(params);
    if (v !== null) n.set(k, v); else n.delete(k);
    setParams(n, { replace: true });
    setPage(1);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Luki migracyjne</h1>
          <p className="muted">Braki, rozbieżności i ryzyka: co trzeba zrobić w A, aby funkcjonalność z B działała poprawnie.</p>
        </div>
      </header>
      <div className="filters">
        <Select label="Kategoria" value={f('category')} onChange={(v) => set('category', v || null)}
                options={[['', 'Wszystkie'], ...Object.entries(DIMENSION_LABEL)]} />
        <Select label="Waga" value={f('severity')} onChange={(v) => set('severity', v || null)}
                options={[['', 'Wszystkie'], ...Object.entries(SEVERITY_LABEL)]} />
        <Select label="Status" value={status} onChange={(v) => set('status', v)}
                options={[['OPEN,IN_PROGRESS', 'Otwarte i w realizacji'], ['', 'Wszystkie'], ...Object.entries(GAP_STATUS_LABEL)]} />
      </div>
      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data?.items.length === 0 && <Empty title="Brak luk dla wybranych filtrów" />}
      <ul className="gap-list">
        {list.data?.items.map((g) => (
          <li key={g.id}>
            <button className={`gap-row sev-${g.severity}`} onClick={() => set('open', g.id)}>
              <span className="rnd"><Icon name={g.category === 'FUNCTIONAL' ? 'cross' : 'gaps'} size={19} /></span>
              <span className="gr-main">
                <strong>{g.title}</strong>
                <span className="small muted">{g.feature.business_capability} · {DIMENSION_LABEL[g.category]}</span>
              </span>
              <span className={`sev-pill sev-${g.severity}`}>{SEVERITY_LABEL[g.severity]}</span>
              <Tag>{GAP_STATUS_LABEL[g.status]}</Tag>
            </button>
          </li>
        ))}
      </ul>
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}
      <GapDrawer id={params.get('open')} onClose={() => set('open', null)} onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}

function GapDrawer({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const [g, setG] = useState<GapDetail>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    setG(undefined); setError(undefined);
    if (id) api.gap(id).then(setG).catch((e) => setError(e.message));
  }, [id]);
  const setStatus = async (s: string) => {
    if (!id) return;
    try { setG(await api.updateGap(id, s)); onChanged(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <Drawer open={!!id} onClose={onClose} wide title={g?.title ?? 'Luka'}>
      {error && <div className="note error">{error}</div>}
      {!g && !error && <Loading />}
      {g && (
        <div className="stack">
          <div className="row-wrap">
            <span className={`sev-pill sev-${g.severity}`}>{SEVERITY_LABEL[g.severity]}</span>
            <Tag>{DIMENSION_LABEL[g.category]}</Tag>
            <StatusBadge status={g.feature.status} />
            <Link className="link" to={`../mapping?open=${g.mapping_id}`}>Mapowanie: {g.feature.name}</Link>
          </div>
          <p>{g.description}</p>
          <div className="two-sides">
            <div className="panel"><h4>Wpływ biznesowy</h4><p className="small">{g.business_impact}</p></div>
            <div className="panel"><h4>Wpływ techniczny</h4><p className="small">{g.technical_impact}</p></div>
          </div>
          <label className="field inline"><span>Status luki</span>
            <select value={g.status} onChange={(e) => setStatus(e.target.value)}>
              {Object.entries(GAP_STATUS_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          <section>
            <h3>Rekomendowane działania</h3>
            {g.recommendation_items.map((r) => (
              <article key={r.id} className="rec-card">
                <div className="row-between"><strong>{r.title}</strong><Tag>{r.priority} · {REC_STATUS_LABEL[r.status]}</Tag></div>
                <p className="small">{r.description}</p>
                <h4>Kryteria akceptacji</h4>
                <ul className="small">{r.acceptance_criteria.map((a) => <li key={a}>{a}</li>)}</ul>
                {r.suggested_tests.length > 0 && <><h4>Testy potwierdzające</h4>
                  <ul className="small">{r.suggested_tests.map((a) => <li key={a}>{a}</li>)}</ul></>}
                {r.dependencies.length > 0 && <><h4>Zależności</h4>
                  <ul className="small">{r.dependencies.map((a) => <li key={a}>{a}</li>)}</ul></>}
              </article>
            ))}
          </section>
          <section>
            <h3>Dowody w aplikacji B</h3>
            <EvidenceList items={g.evidence_refs} />
          </section>
        </div>
      )}
    </Drawer>
  );
}
