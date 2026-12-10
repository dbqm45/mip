import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, CriterionStatus, ReadinessCriterion } from '../api';
import { useAsync } from '../hooks';
import { AnalysisContext, Banner, DataList, Drawer, DrawerSection, Empty, ErrorNote, Loading, PageHeader, Pill, RowMain, Section, Tag } from '../components/ui';
import { fmtDate, stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * Replacement readiness: can the source application be switched off? A reading from facts and from what people have
 * attested, never a decision. A criterion nobody can evidence is unknown, not met, and 100% mapped does not mean ready.
 */

const StatusPill = ({ status }: { status: CriterionStatus }) => <Pill kind="criterion" value={status} />;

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

  const list = (kind: ReadinessCriterion['kind'], label: string) => {
    const rows = r?.criteria.filter((c) => c.kind === kind) ?? [];
    return (
      <DataList
        label={label}
        columns={[{ width: 'minmax(0, 1fr)' }, { width: '160px', end: true }]}
        rows={rows}
        rowKey={(c) => c.key}
        selected={openKey}
        onOpen={(c) => setOpen(c.key)}
        cells={(c) => [
          <RowMain title={c.title} meta={c.attestation
            ? `${c.attestation.status === 'MET' ? 'Confirmed' : 'Rejected'} by ${c.attestation.by} · ${fmtDate(c.attestation.at)}`
            : c.detail} />,
          <>
            {c.attestation?.stale && <Tag tone="wa" title="Made on other commits than the latest analysis">Stale</Tag>}
            <StatusPill status={c.status} />
          </>,
        ]}
      />
    );
  };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('readiness')}
        subtitle="Can the source application be switched off? This is a reading, not a decision. What the tool cannot see is attested by a person, on the commits of the latest analysis."
        context={r?.analysis && <AnalysisContext analysis={r.analysis} />}
      />
      <ErrorNote error={data.error} />
      {data.loading && !r && <Loading />}
      {r && !r.analysis && <Empty icon="flag" title="No analysis yet"><p>Run an analysis on the Overview page first.</p></Empty>}
      {r?.analysis && verdict && (
        <>
          <Banner verdict tone={verdict.tone} icon={verdict.icon} title={verdict.label}
                  actions={<span className="small banner-end">{r.counts.MET} met &middot; {r.counts.NOT_MET} not met &middot; {r.counts.UNKNOWN} unknown</span>}>
            <span>{verdict.hint}</span>
          </Banner>
          <Section title="From the analysis" count={r.criteria.filter((c) => c.kind === 'derived').length}>
            {list('derived', 'Criteria from the analysis')}
          </Section>
          <Section title="Confirmed by people" count={r.criteria.filter((c) => c.kind === 'attested').length}
                   hint="what the tool cannot see">
            {list('attested', 'Criteria confirmed by people')}
          </Section>
        </>
      )}
      <CriterionDrawer c={open} projectId={projectId} onClose={() => setOpen(null)} onSaved={data.reload} />
    </div>
  );
}

/** One criterion: what it rests on and, for one a person attests, the confirmation with its reason. */
function CriterionDrawer({ c, projectId, onClose, onSaved }: {
  c?: ReadinessCriterion; projectId: string; onClose: () => void; onSaved: () => void;
}) {
  const [comment, setComment] = useState('');
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);
  useEffect(() => { setComment(''); setError(undefined); }, [c?.key]);
  const save = async (status: 'MET' | 'NOT_MET') => {
    if (!c) return;
    setBusy(true);
    try { await api.attest(projectId, { criterion: c.key, status, comment: comment.trim() }); setComment(''); setError(undefined); onSaved(); }
    catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const attested = c?.kind === 'attested';
  return (
    <Drawer open={!!c} onClose={onClose} title={c?.title ?? 'Criterion'}
            subtitle={c && <>
              <StatusPill status={c.status} />
              <Tag>{attested ? 'Confirmed by a person' : 'From the analysis'}</Tag>
              {c.attestation?.stale && <Tag tone="wa" title="Made on other commits than the latest analysis">Stale</Tag>}
            </>}
            footer={c && attested && <>
              <button className="btn" disabled={busy || !comment.trim()} onClick={() => save('NOT_MET')}>Reject: not met</button>
              <button className="btn primary" disabled={busy || !comment.trim()} onClick={() => save('MET')}>Confirm: met</button>
            </>}>
      {c && (
        <div className="stack">
          <p>{c.detail}</p>
          {c.items.length > 0 && (
            <DrawerSection title="What it rests on" icon="search">
              <ul className="small">{c.items.map((i, n) => <li key={n}>{i}</li>)}</ul>
            </DrawerSection>
          )}
          {c.attestation && (
            <p className="small muted">{c.attestation.status === 'MET' ? 'Confirmed' : 'Rejected'} by {c.attestation.by} &middot; {fmtDate(c.attestation.at)}</p>
          )}
          {attested && (
            <label className="field"><span>What does this rest on? (required)</span>
              <textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)} />
            </label>
          )}
          <ErrorNote error={error} />
        </div>
      )}
    </Drawer>
  );
}
