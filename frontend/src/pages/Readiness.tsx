import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, Mapping, ReadinessCriterion } from '../api';
import { useAsync } from '../hooks';
import { CountKey, Drawer, DrawerSection, Empty, ErrorNote, Loading, PageHeader, Pill, StateDot, StatusBar, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, plain, stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * Replacement readiness: can the source application be switched off? A reading from facts and from what people have
 * attested, never a decision. A criterion nobody can evidence is not known, not met, and 100% mapped does not mean ready.
 */

const ORDER = ['MET', 'NOT_MET', 'UNKNOWN'];
/** where the work behind a criterion read from the analysis is done */
const WHERE: Record<string, [string, string]> = {
  requirements_decided: ['decisions', 'Open Decisions'],
  functional_equivalence: ['features', 'Open Features'],
  open_gaps: ['gaps', 'Open Gaps'],
  tests_and_evidence: ['verification', 'Open Verification'],
  blockers: ['readiness/exit-plan', 'Open the exit plan'],
  inventory_classified: ['readiness/exit-plan', 'Open the exit plan'],
};

export function ReadinessPage() {
  const { projectId, dashboard } = useProject();
  const data = useAsync(() => api.readiness(projectId), [projectId, dashboard?.latest_analysis?.id]);
  const r = data.data;
  const [params, setParams] = useSearchParams();
  const openKey = params.get('open');
  const setOpen = (key: string | null) => {
    const n = new URLSearchParams(params);
    if (key) n.set('open', key); else n.delete('open');
    setParams(n, { replace: true });
  };
  const open = r?.criteria.find((c) => c.key === openKey);
  const verdict = r && stateOf('verdict', r.verdict);

  const column = (kind: ReadinessCriterion['kind'], title: string, note: string) => (
    <section className="panel crit-col" aria-labelledby={`crit-${kind}`}>
      <div className="crit-col-head"><h2 id={`crit-${kind}`}>{title}</h2><span>{note}</span></div>
      <ul className="crit-list">
        {r?.criteria.filter((c) => c.kind === kind).map((c) => {
          const s = stateOf('criterion', c.status);
          return (
            <li key={c.key} className={openKey === c.key ? 'is-selected' : undefined}>
              <span className={`crit-icon tone-${s.tone}`} role="img" aria-label={s.label}><Icon name={s.icon} size={16} stroke={2} /></span>
              <button type="button" className="crit-main" onClick={() => setOpen(c.key)} aria-haspopup="dialog">
                <strong>{plain(c.title)}</strong>
                {c.detail.replace(/\.$/, '') !== c.title && <span className="small muted">{plain(c.detail)}</span>}
                {c.attestation && (
                  <span className="small muted">{c.attestation.status === 'MET' ? 'Confirmed' : 'Rejected'} by {c.attestation.by} · {fmtDate(c.attestation.at)}
                    {c.attestation.stale && <> · <Tag tone="wa" title="Made on other commits than the latest analysis">Stale</Tag></>}</span>
                )}
                {c.items.length > 0 && <span className="chips">{c.items.slice(0, 3).map((i, n) => <span key={n} className="chip is-static">{plain(i)}</span>)}</span>}
              </button>
              {kind === 'attested' && <button type="button" className="btn small" onClick={() => setOpen(c.key)}>{c.attestation ? 'Change' : 'Confirm'}</button>}
            </li>
          );
        })}
      </ul>
    </section>
  );

  return (
    <div className="page">
      <PageHeader title={pageTitle('readiness')} />
      <ErrorNote error={data.error} />
      {data.loading && !r && <Loading />}
      {r && !r.analysis && <Empty icon="flag" title="No analysis yet"><p>Run an analysis on the <Link className="link" to={`/p/${projectId}`}>Overview</Link> first.</p></Empty>}
      {r?.analysis && verdict && (
        <>
          <section className="panel verdict-card" aria-label="Verdict">
            <div className="verdict-main">
              <span className={`verdict-icon tone-${verdict.tone}`}><Icon name={verdict.icon} size={24} stroke={2} /></span>
              <div><strong>{verdict.label}</strong><span className="small muted">{verdict.hint}</span></div>
            </div>
            <div className="verdict-bar">
              <StatusBar kind="criterion" dist={r.counts} order={ORDER} label="Criteria" size="large" />
              <CountKey kind="criterion" dist={r.counts} order={ORDER} />
            </div>
          </section>
          <div className="crit-grid">
            {column('derived', 'Read from the analysis', 'Updates with every run')}
            {column('attested', 'Confirmed by a person', 'MIP cannot see these in code')}
          </div>
        </>
      )}
      <CriterionPanel c={open} onClose={() => setOpen(null)} onSaved={data.reload} />
    </div>
  );
}

/** One criterion: what it rests on and, for one a person confirms, the confirmation with its reason. */
function CriterionPanel({ c, onClose, onSaved }: { c?: ReadinessCriterion; onClose: () => void; onSaved: () => void }) {
  const { projectId, dashboard } = useProject();
  const [comment, setComment] = useState('');
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);
  useEffect(() => { setComment(''); setError(undefined); }, [c?.key]);
  const derived = c?.kind === 'derived';
  // the state of each feature a criterion names (the items of most criteria are features of B)
  const mappings = useAsync(() => (derived ? api.allMappings(projectId) : Promise.resolve(undefined)), [projectId, derived, dashboard?.latest_analysis?.id]);
  const byName = useMemo(() => new Map((mappings.data?.items ?? []).map((m): [string, Mapping] => [m.source_feature.name, m])), [mappings.data]);
  const save = async (status: 'MET' | 'NOT_MET') => {
    if (!c) return;
    setBusy(true);
    try { await api.attest(projectId, { criterion: c.key, status, comment: comment.trim() }); setComment(''); setError(undefined); onSaved(); }
    catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const where = c && WHERE[c.key];
  return (
    <Drawer open={!!c} onClose={onClose} wide title={c ? plain(c.title) : 'Criterion'}
            subtitle={c && <>
              <Pill kind="criterion" value={c.status} />
              <Tag>{derived ? 'From the analysis' : 'Confirmed by a person'}</Tag>
              {c.attestation?.stale && <Tag tone="wa" title="Made on other commits than the latest analysis">Stale</Tag>}
            </>}
            footer={c && (derived
              ? where && <Link className="btn primary" to={`/p/${projectId}/${where[0]}`}>{where[1]}<Icon name="forward" size={16} /></Link>
              : <>
                  <button className="btn" disabled={busy || !comment.trim()} onClick={() => save('NOT_MET')}>Not met</button>
                  <button className="btn primary" disabled={busy || !comment.trim()} onClick={() => save('MET')}><Icon name="check" size={16} />Confirm: met</button>
                </>)}>
      {c && (
        <div className="stack">
          <p className="lead">{plain(c.detail)}</p>
          {c.items.length > 0 && (
            <DrawerSection title="What it rests on" bare>
              <ul className="fp-list">
                {c.items.map((i, n) => {
                  const m = byName.get(i);
                  return (
                    <li key={n}>
                      {m && <StateDot kind="status" value={m.source_feature.status} />}
                      <strong className="grow ellipsis">{plain(i)}</strong>
                      {m && <Pill kind="status" value={m.source_feature.status} />}
                    </li>
                  );
                })}
              </ul>
            </DrawerSection>
          )}
          {c.attestation && (
            <p className="small muted">{c.attestation.status === 'MET' ? 'Confirmed' : 'Rejected'} by {c.attestation.by} · {fmtDate(c.attestation.at)}
              {c.attestation.comment && <>: “{c.attestation.comment}”</>}</p>
          )}
          {!derived && (
            <label className="field"><span>What does this rest on? (needed)</span>
              <textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="For example: the runbook was tested on 12 Nov with the support team" />
            </label>
          )}
          <ErrorNote error={error} />
        </div>
      )}
    </Drawer>
  );
}
