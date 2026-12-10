import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ExitPlan, ExitPlanItem } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import {
  Banner, Drawer, Empty, ErrorNote, ExportButton, Loading, PageHeader, Pill, Segmented, StatCard, StatGroup, StateDot, StatusBar, Tag,
} from '../components/ui';
import { Icon } from '../components/icons';
import { Capabilities } from '../components/Capabilities';
import { InventoryImport } from '../components/InventoryImport';
import { RequirementPanel } from '../components/RequirementPanel';
import { FeaturePanel } from '../components/FeaturePanel';
import { fmtDay, plain, stateOf, TERMS, VERDICT_ORDER } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * The exit plan: which features can move to the target application, which need more, and who each one waits for.
 * For anybody to read, not only for engineers. Every figure is derived by the server from the requirements, their
 * assessments and open questions; the only thing typed here is the date the switch-off is aimed at.
 */

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The date the switch-off is aimed at: set, changed or removed in a band under the header. */
function DeadlineEditor({ plan, projectId, onDone }: { plan: ExitPlan; projectId: string; onDone: (saved: boolean) => void }) {
  const [value, setValue] = useState(plan.deadline ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const save = async (deadline: string | null) => {
    setBusy(true);
    try { await api.setExitDeadline(projectId, deadline); onDone(true); }
    catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  return (
    <Banner tone="neu" icon="flag" title="Switch-off date"
            actions={<span className="row-wrap">
              <input type="date" aria-label="Date of the switch-off" value={value} onChange={(e) => setValue(e.target.value)} />
              <button className="btn small primary" disabled={busy || !value} onClick={() => save(value)}>Save</button>
              {plan.deadline && <button className="btn small ghost" disabled={busy} onClick={() => save(null)}>Remove</button>}
              <button className="btn small ghost" onClick={() => onDone(false)}>Cancel</button>
            </span>}>
      <span>Say when B is to be switched off, to see what threatens the date.<ErrorNote error={error} /></span>
    </Banner>
  );
}

const keyOf = (i: ExitPlanItem) => i.requirement_id;
type Show = '' | 'risk' | 'OUT_OF_SCOPE' | (typeof VERDICT_ORDER)[number];

export function ExitPlanPage() {
  const { projectId, dashboard, refresh } = useProject();
  const data = useAsync(() => api.exitPlan(projectId), [projectId, dashboard?.latest_analysis?.id]);
  const { get, set } = useUrlFilters();
  const plan = data.data;
  const [importing, setImporting] = useState(false);
  const [managing, setManaging] = useState(false);
  const [dating, setDating] = useState(false);
  const [unfolded, setUnfolded] = useState<string | null>();
  const changed = () => { data.reload(); refresh(); };
  const [exportError, setExportError] = useState<Error>();
  const save = async (format: 'csv' | 'markdown') => {
    setExportError(undefined);
    try { await api.downloadExitPlan(projectId, format); } catch (e) { setExportError(e as Error); }
  };
  // The plan is there as soon as there is anything to read: an analysed project, or a table that was imported.
  const hasPlan = !!plan && (!!plan.analysis || plan.counts.total > 0);

  const show = get('show') as Show;
  const shows = (i: ExitPlanItem) => (show === 'OUT_OF_SCOPE' ? !i.in_scope : i.in_scope && (!show || (show === 'risk' ? i.at_risk : i.verdict === show)));
  const open = plan?.items.find((i) => keyOf(i) === get('open'));
  // a feature with a pair opens in the feature panel, on its exit plan; one without (imported, or with nothing in A) in a drawer
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, plan?.analysis?.id]);
  const byReq = useMemo(() => new Map((mappings.data?.items ?? []).flatMap((m) => (m.requirement ? [[m.requirement.id, m] as const] : []))), [mappings.data]);
  const openMapping = open ? byReq.get(open.requirement_id)?.id ?? null : null;
  const c = plan?.counts;
  const groups = (plan?.groups ?? []).filter((g) => plan!.items.some((i) => i.capability === g.name && shows(i)));
  // one area open at a time: the first (most at risk) until somebody picks another
  const openArea = unfolded === undefined ? groups[0]?.name ?? null : unfolded;
  const left = plan?.days_left;

  return (
    <div className="page">
      <PageHeader title={pageTitle('readiness')}
                  actions={<>
                    {hasPlan && <button className="btn" onClick={() => setManaging(true)}>Areas</button>}
                    <button className="btn" onClick={() => setImporting(true)}><Icon name="download" size={16} />Import a table</button>
                    {hasPlan && <button className="btn" onClick={() => setDating(true)}><Icon name="flag" size={16} />{plan!.deadline ? 'Change the deadline' : 'Set a deadline'}</button>}
                    {hasPlan && <ExportButton format="CSV" onClick={() => save('csv')} />}
                    {hasPlan && <ExportButton format="report" onClick={() => save('markdown')} />}
                  </>} />
      <ErrorNote error={data.error ?? exportError} />
      {data.loading && !plan && <Loading />}
      {plan && !hasPlan && (
        <Empty icon="inbox" title="Nothing to read yet"
               action={<button className="btn primary" onClick={() => setImporting(true)}>Import a table</button>}>
          <p>Import the table of views and processes your team keeps, or run an analysis on the <Link to={`/p/${projectId}`}>Overview</Link>.</p>
        </Empty>
      )}
      <Capabilities open={managing} projectId={projectId} onClose={() => setManaging(false)} onChanged={changed} />
      <InventoryImport open={importing} onClose={() => setImporting(false)} projectId={projectId} onImported={changed} />

      {hasPlan && c && (
        <>
          {dating && <DeadlineEditor plan={plan} projectId={projectId} onDone={(saved) => { setDating(false); if (saved) data.reload(); }} />}

          <StatGroup label="Features in the plan by whether they can leave B" cols={5}>
            <StatCard state={{ kind: 'featureVerdict', value: 'READY' }} value={c.verdicts.READY} label="Can leave B" sub="Ready to switch off" to="?show=READY" />
            <StatCard state={{ kind: 'featureVerdict', value: 'NEEDS_WORK' }} value={c.verdicts.NEEDS_WORK} label="Needs work"
                      sub={c.needs_owner > 0 ? `${c.needs_owner} have no owner yet` : 'Each has an owner'} to="?show=NEEDS_WORK" />
            <StatCard state={{ kind: 'featureVerdict', value: 'BLOCKED' }} value={c.verdicts.BLOCKED} label="Blocked" sub="Waiting on something else" to="?show=BLOCKED" />
            <StatCard state={{ kind: 'featureVerdict', value: 'UNKNOWN' }} value={c.verdicts.UNKNOWN} label="Not known" sub="Not assessed by a person" to="?show=UNKNOWN" />
            <StatCard value={plan.deadline ? fmtDay(plan.deadline) : 'None'} label="Deadline"
                      sub={plan.deadline == null ? 'No switch-off date is set'
                        : `${left! < 0 ? `${plural(-left!, 'day')} overdue` : left === 0 ? 'Due today' : `${plural(left!, 'day')} left`}${c.at_risk ? ` · ${c.at_risk} threaten it` : ''}`} />
          </StatGroup>

          <section className="decide-group" aria-labelledby="by-area">
            <div className="decide-group-head">
              <h2 id="by-area">By area</h2>
              <span>most at risk first, one area open at a time</span>
              <span className="toolbar-end">
                <Segmented label="Show" value={show} onChange={(v) => { set('show', v || null); setUnfolded(undefined); }}
                           options={[{ value: '' as Show, label: 'All', count: c.in_scope },
                                     ...VERDICT_ORDER.filter((v) => c.verdicts[v]).map((v) => ({ value: v as Show, label: stateOf('featureVerdict', v).label, count: c.verdicts[v] })),
                                     ...(plan.deadline && c.at_risk ? [{ value: 'risk' as Show, label: 'Threaten the date', count: c.at_risk }] : []),
                                     ...(c.out_of_scope ? [{ value: 'OUT_OF_SCOPE' as Show, label: 'Out of scope', count: c.out_of_scope }] : [])]} />
              </span>
            </div>
            {groups.length === 0 && <Empty icon="search" title="No feature here"><p>Pick another tab above.</p></Empty>}
            {groups.map((g) => {
              const isOpen = openArea === g.name;
              const rows = plan.items.filter((i) => i.capability === g.name && shows(i));
              const v = g.verdicts;
              return (
                <article key={g.name ?? '-'} className="panel exit-area">
                  <div className="exit-area-head">
                    <button type="button" className="fold" aria-expanded={isOpen} onClick={() => setUnfolded(isOpen ? null : g.name)}>
                      <Icon name={isOpen ? 'chevronDown' : 'forward'} size={16} />{g.name ?? TERMS.noArea}
                      <span className="small muted">{plural(g.in_scope, 'feature')}</span>
                    </button>
                    <span className="exit-area-sum">
                      <span className="exit-area-bar"><StatusBar dist={v} kind="featureVerdict" order={VERDICT_ORDER} label="Whether the features of this area can leave B" /></span>
                      <span className="small muted">{VERDICT_ORDER.filter((x) => v[x]).map((x) => `${stateOf('featureVerdict', x).label} ${v[x]}`).join(' · ')}</span>
                      {g.ready_to_commit ? <Tag tone="ok">Ready to commit</Tag> : <Tag>Not ready to commit</Tag>}
                    </span>
                  </div>
                  {g.commit_blockers.length > 0 && <p className="small muted exit-area-why">Holds it back: {g.commit_blockers.join(' · ')}</p>}
                  {isOpen && (
                    <table className="table">
                      <thead><tr><th>Feature in B</th><th>Can it leave B?</th><th>Why</th><th>Owner</th><th>Blocks switch-off</th></tr></thead>
                      <tbody>
                        {rows.map((i) => {
                          const m = byReq.get(i.requirement_id);
                          return (
                            <tr key={keyOf(i)} className={get('open') === keyOf(i) ? 'is-selected' : undefined}>
                              <td>
                                <button type="button" className="link-cell" onClick={() => set('open', keyOf(i))} aria-haspopup="dialog">
                                  {m && <StateDot kind="status" value={m.source_feature.status} />}<strong>{i.feature}</strong>
                                </button>
                              </td>
                              <td><Pill kind="featureVerdict" value={i.verdict} /></td>
                              <td className="small">{plain(i.verdict_reason)}</td>
                              <td>{i.owner_team ? <span title={stateOf('ownerCertainty', i.owner_certainty).label}>{i.owner_team}{i.owner_certainty === 'PROBABLE' ? ' ?' : ''}</span> : <span className="muted">No owner</span>}</td>
                              <td className="muted">{i.in_scope ? stateOf('sunsetBlocker', i.sunset_blocker).label : '—'}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </article>
              );
            })}
          </section>

          {plan.waiting.length > 0 && (
            <section className="decide-group" aria-labelledby="waiting">
              <div className="decide-group-head"><h2 id="waiting">Waiting for</h2><span>who holds features back</span></div>
              <div className="panel table-panel">
                <table className="table">
                  <thead><tr><th>Who</th><th>Features that wait for them</th><th className="actions">At risk</th></tr></thead>
                  <tbody>
                    {plan.waiting.map((w) => (
                      <tr key={w.who}>
                        <td><strong>{w.who}</strong></td>
                        <td>
                          <span className="chips">
                            {w.items.map((i) => (
                              <button key={i.requirement_id} type="button" className="chip" onClick={() => set('open', i.requirement_id)}>{i.feature}</button>
                            ))}
                          </span>
                        </td>
                        <td className="actions">{w.at_risk || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <FeaturePanel mappingId={openMapping} tab="exit" onClose={() => set('open', null)} onChanged={changed} />
          <Drawer open={!!open && !openMapping} onClose={() => set('open', null)} wide title={open?.feature ?? ''}
                  subtitle={open && <>
                    <Pill kind="featureVerdict" value={open.verdict} />
                    <Tag>{open.capability ?? TERMS.noArea}</Tag>
                  </>}>
            {open && <RequirementPanel key={open.requirement_id} requirementId={open.requirement_id} inline onChanged={changed} />}
          </Drawer>
        </>
      )}
    </div>
  );
}
