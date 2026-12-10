import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ExitPlan, ExitPlanItem } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import {
  AnalysisContext, Banner, DataList, Drawer, Empty, ErrorNote, ExportButton, FilterBar, Legend, Loading, PageHeader, Pill, RowMain, SearchField, Section,
  Select, StatCard, StatGroup, StatusBar, Tag,
} from '../components/ui';
import { Capabilities } from '../components/Capabilities';
import { InventoryImport } from '../components/InventoryImport';
import { RequirementPanel } from '../components/RequirementPanel';
import { FeaturePanel } from '../components/FeaturePanel';
import { fmtDay, stateOf, STATES, TERMS, VERDICT_ORDER } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * The exit plan: which features can move to the target application, which need more, and who each one waits for.
 * For anybody to read, not only for engineers. Every figure is derived by the server from the requirements, their
 * assessments and open questions; the only thing typed here is the date the switch-off is aimed at.
 */

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function sentence(plan: ExitPlan): string {
  const { in_scope, verdicts: v, out_of_scope } = plan.counts;
  if (!in_scope) return 'No feature is in scope yet.';
  return `${v.READY} of ${plural(in_scope, 'feature')} can move, ${v.NEEDS_WORK} need assessment, ${v.BLOCKED} ${v.BLOCKED === 1 ? 'is' : 'are'} blocked `
    + `and ${v.UNKNOWN} ${v.UNKNOWN === 1 ? 'is' : 'are'} not known yet.${out_of_scope ? ` ${out_of_scope} left out of scope.` : ''}`;
}

/** The distance to the date the switch-off is aimed at, and what threatens it. */
function Deadline({ plan, projectId, onSaved }: { plan: ExitPlan; projectId: string; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(plan.deadline ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const save = async (deadline: string | null) => {
    setBusy(true);
    try { await api.setExitDeadline(projectId, deadline); setEditing(false); setError(undefined); onSaved(); }
    catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const left = plan.days_left;
  const risk = plan.counts.at_risk;
  const tone = left == null ? 'neu' : left < 0 ? 'bad' : risk > 0 ? 'wa' : 'ok';
  const title = plan.deadline == null ? 'No deadline set'
    : left! < 0 ? `${plural(-left!, 'day')} overdue` : left === 0 ? 'Due today' : `${plural(left!, 'day')} left`;
  return (
    <Banner tone={tone} icon="flag" title={title}
            actions={editing ? (
              <span className="row-wrap">
                <input type="date" aria-label="Date of the switch-off" value={value} onChange={(e) => setValue(e.target.value)} />
                <button className="btn small primary" disabled={busy || !value} onClick={() => save(value)}>Save</button>
                {plan.deadline && <button className="btn small ghost" disabled={busy} onClick={() => save(null)}>Remove</button>}
                <button className="btn small ghost" onClick={() => { setEditing(false); setValue(plan.deadline ?? ''); }}>Cancel</button>
              </span>
            ) : (
              <button className="btn small ghost banner-end" onClick={() => setEditing(true)}>{plan.deadline ? 'Change deadline' : 'Set deadline'}</button>
            )}>
      <span>
        {plan.deadline ? `The switch-off is aimed at ${fmtDay(plan.deadline)}. ` : 'Say when the source application is to be switched off, to see how far it is. '}
        {risk > 0 ? `${plural(risk, 'feature')} ${risk === 1 ? 'threatens' : 'threaten'} it: not ready, and not known to be harmless.` : 'Nothing threatens it.'}
        <ErrorNote error={error} />
      </span>
    </Banner>
  );
}

const keyOf = (i: ExitPlanItem) => i.requirement_id;

export function ExitPlanPage() {
  const { projectId, dashboard, refresh } = useProject();
  const data = useAsync(() => api.exitPlan(projectId), [projectId, dashboard?.latest_analysis?.id]);
  const { get, set } = useUrlFilters();
  const plan = data.data;
  const [importing, setImporting] = useState(false);
  const [managing, setManaging] = useState(false);
  const changed = () => { data.reload(); refresh(); };
  const [exportError, setExportError] = useState<Error>();
  const save = async (format: 'csv' | 'markdown') => {
    setExportError(undefined);
    try { await api.downloadExitPlan(projectId, format); } catch (e) { setExportError(e as Error); }
  };
  // The plan is there as soon as there is anything to read: an analysed project, or a table that was imported.
  const hasPlan = !!plan && (!!plan.analysis || plan.counts.total > 0);

  const q = get('q').toLowerCase(), verdict = get('verdict'), area = get('area'), risk = get('risk') === '1';
  const items = (plan?.items ?? []).filter((i) =>
    (verdict ? i.verdict === verdict : i.in_scope)
    && (!area || (area === '-' ? i.capability == null : i.capability === area))
    && (!risk || i.at_risk)
    && (!q || `${i.feature} ${i.feature_key}`.toLowerCase().includes(q)));
  const open = plan?.items.find((i) => keyOf(i) === get('open'));
  // a feature with a pair opens in the feature panel, on its exit plan; one without (imported, or with nothing in A) in a drawer
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, plan?.analysis?.id]);
  const mappingOf = useMemo(() => new Map((mappings.data?.items ?? []).flatMap((m) => (m.requirement ? [[m.requirement.id, m.id] as const] : []))), [mappings.data]);
  const openMapping = open ? mappingOf.get(open.requirement_id) ?? null : null;
  const areas = [...new Set((plan?.items ?? []).map((i) => i.capability))].sort((a, b) => (a ?? '~').localeCompare(b ?? '~'));
  const c = plan?.counts;

  return (
    <div className="page">
      <PageHeader title={pageTitle('readiness')} subtitle={hasPlan ? sentence(plan!) : 'Which features can move to the target application, which need more, and who each one waits for.'}
                  context={plan?.analysis && <AnalysisContext analysis={plan.analysis} />}
                  actions={<>
                    {hasPlan && <button className="btn" onClick={() => setManaging(true)}>Areas</button>}
                    {hasPlan && <ExportButton format="CSV" onClick={() => save('csv')} />}
                    {hasPlan && <ExportButton format="report" onClick={() => save('markdown')} />}
                    <button className="btn" onClick={() => setImporting(true)}>Import a table</button>
                  </>} />
      <ErrorNote error={data.error ?? exportError} />
      {data.loading && !plan && <Loading />}
      {plan && !hasPlan && (
        <Empty icon="inbox" title="Nothing to read yet"
               action={<button className="btn primary" onClick={() => setImporting(true)}>Import a table</button>}>
          <p>Import the table of views and processes your team keeps, or run an analysis on the <Link to={`/p/${projectId}/overview`}>Overview</Link> page.</p>
        </Empty>
      )}
      <Capabilities open={managing} projectId={projectId} onClose={() => setManaging(false)} onChanged={changed} />
      <InventoryImport open={importing} onClose={() => setImporting(false)} projectId={projectId} onImported={changed} />

      {hasPlan && c && (
        <>
          <Deadline key={plan.deadline ?? 'none'} plan={plan} projectId={projectId} onSaved={data.reload} />

          <StatGroup label="Features in scope by what can be done with them" cols={6}>
            {VERDICT_ORDER.map((v) => (
              <StatCard key={v} to={`?verdict=${v}`} tone={stateOf('featureVerdict', v).tone} value={c.verdicts[v]}
                        label={stateOf('featureVerdict', v).label} title={stateOf('featureVerdict', v).hint} />
            ))}
            <StatCard tone="bad" value={c.sunset_blocker.YES} label="Stop the switch-off" title={stateOf('sunsetBlocker', 'YES').hint}
                      sub={c.sunset_blocker.UNKNOWN > 0 ? `${c.sunset_blocker.UNKNOWN} not answered yet` : undefined} />
            <StatCard to="?risk=1" tone={c.at_risk ? 'wa' : 'ok'} value={c.at_risk} label="Threaten the deadline"
                      title="Not ready, and not known to be harmless for the switch-off"
                      sub={c.needs_owner > 0 ? `${c.needs_owner} without an owner` : undefined} />
          </StatGroup>

          <Section title="By area" count={plan.groups.length} hint="most at risk first"
                   actions={<Legend label="What the colours mean" items={VERDICT_ORDER.map((v) => ({
                     label: stateOf('featureVerdict', v).label, color: STATES.featureVerdict[v].color, value: c.verdicts[v], hint: stateOf('featureVerdict', v).hint,
                   }))} />}>
            <DataList
              label="Areas and what can move in each"
              columns={[{ width: 'minmax(0, 1fr)' }, { width: '280px' }, { width: '210px', end: true }]}
              rows={plan.groups}
              rowKey={(g) => g.name ?? '-'}
              onOpen={(g) => set('area', g.name ?? '-')}
              rowTitle={() => 'Show the features of this area'}
              cells={(g) => [
                <RowMain title={g.name ?? TERMS.noArea} meta={`${plural(g.in_scope, 'feature')} · ${g.ready_to_commit ? 'scope ready to commit' : `not ready to commit: ${g.commit_blockers.join(', ')}`}`} />,
                <StatusBar dist={g.verdicts} kind="featureVerdict" order={VERDICT_ORDER} label="What can move in this area" />,
                g.at_risk > 0 ? <Tag tone="wa">{g.at_risk} threaten the deadline</Tag> : <Tag tone="ok">On track</Tag>,
              ]}
            />
          </Section>

          <Section title="Waiting for" count={plan.waiting.length} hint="who holds features back">
            <DataList
              label="Features that wait for an answer, by who is asked"
              columns={[{ width: 'minmax(0, 1fr)' }, { width: '170px', end: true }]}
              groups={plan.waiting.map((w) => ({
                key: w.who, title: w.who,
                meta: <span className="count">{plural(w.count, 'feature')}{w.at_risk ? `, ${w.at_risk} at risk` : ''}</span>, rows: w.items,
              }))}
              rowKey={(i) => i.requirement_id}
              onOpen={(i) => set('open', i.requirement_id)}
              cells={(i) => [<RowMain title={i.feature} meta={i.reason} />, <Pill kind="featureVerdict" value={i.verdict} />]}
              empty={<Empty icon="check" title="Nobody holds anything back"><p>No feature waits for an answer from a person or a team.</p></Empty>}
            />
          </Section>

          <Section title="Features" count={items.length} hint={verdict === 'OUT_OF_SCOPE' ? 'left out of scope' : 'in scope'}>
            <FilterBar
              label="Filter the features"
              search={<SearchField value={get('q')} onChange={(v) => set('q', v || null)} placeholder="Search features" />}
              toggles={(
                <label className="check toggle">
                  <input type="checkbox" checked={risk} onChange={(e) => set('risk', e.target.checked ? '1' : null)} /> Only what threatens the deadline
                </label>
              )}
              status={<Select label="Verdict" value={verdict} onChange={(v) => set('verdict', v || null)}
                              options={[['', 'In scope'], ...[...VERDICT_ORDER, 'OUT_OF_SCOPE' as const].map((v) => [v, stateOf('featureVerdict', v).label] as [string, string])]} />}
              area={<Select label={TERMS.area} value={area} onChange={(v) => set('area', v || null)}
                             options={[['', 'All'], ...areas.map((a) => [a ?? '-', a ?? TERMS.noArea] as [string, string])]} />}
              count={plural(items.length, 'feature')}
            />
            <DataList
              wide
              label="Features and what can be done with them"
              columns={[{ label: 'Feature', width: 'minmax(0, 1fr)' }, { label: 'Can it move?', width: '170px' }, { label: 'Switch-off', width: '190px' },
                { label: 'Owner', width: '170px', end: true }]}
              rows={items}
              rowKey={keyOf}
              selected={get('open') || null}
              onOpen={(i) => set('open', i.requirement_id)}
              cells={(i) => [
                <RowMain title={i.feature} meta={i.verdict_reason} />,
                <Pill kind="featureVerdict" value={i.verdict} />,
                i.in_scope ? <Pill kind="sunsetBlocker" value={i.sunset_blocker} /> : null,
                i.owner_team ? <span title={stateOf('ownerCertainty', i.owner_certainty).label}>{i.owner_team}{i.owner_certainty === 'PROBABLE' ? ' ?' : ''}</span> : <span className="muted">—</span>,
              ]}
              empty={<Empty icon="search" title="No feature matches"><p>Change the filters above.</p></Empty>}
            />
          </Section>

          <FeaturePanel mappingId={openMapping} tab="exit" onClose={() => set('open', null)} onChanged={changed} />
          <Drawer open={!!open && !openMapping} onClose={() => set('open', null)} title={open?.feature ?? ''}
                  subtitle={open && <>
                    <Pill kind="featureVerdict" value={open.verdict} />
                    <Tag>{open.capability ?? TERMS.noArea}</Tag>
                  </>}>
            {open && (
              <div className="stack">
                <div className="row-wrap">
                  <Link className="btn ghost small" to={`/p/${projectId}/features?q=${encodeURIComponent(open.feature_key)}`}>Compare ›</Link>
                </div>
                <RequirementPanel key={open.requirement_id} requirementId={open.requirement_id} onChanged={changed} />
              </div>
            )}
          </Drawer>
        </>
      )}
    </div>
  );
}
