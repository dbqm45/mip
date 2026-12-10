import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, Feature, FeatureRef, Mapping, MigrationStatus } from '../api';
import { useAsync } from '../hooks';
import { AppsContext, Confidence, CoverageStrip, Drawer, DrawerSection, Empty, ErrorNote, FilterBar, Loading, PageHeader, Pager, Pill, PresenceLegend, SearchField, Select, StatCard, StatGroup, StatusBar, Tag } from '../components/ui';
import { Presence, RELATION_LABEL, TERMS } from '../labels';
import { Icon } from '../components/icons';
import { RequirementPanel } from '../components/RequirementPanel';
import { pageTitle, useProject } from './ProjectLayout';

/** Functional Migration Comparison View (FR-09): source (application B) on the left, target (application A) on the right. */

type Mode = 'all' | 'todo' | 'done';

interface Item { id: string; name: string; key?: string; status?: MigrationStatus }
interface Row {
  id: string;
  capability: string;
  kind: 'mapped' | 'no-equivalent' | 'target-only';
  mapping?: Mapping;
  src: Item[];
  tgt: Item[];
  srcTone: Presence;
  tgtTone: Presence;
}

const OTHER = TERMS.noArea;
const PAGE_ROWS = 20;
const DONE: MigrationStatus[] = ['IMPLEMENTED', 'FUNCTIONALLY_VERIFIED', 'DIFFERENT_BY_DESIGN'];

const toItem = (f: FeatureRef): Item => ({ id: f.id, name: f.name, key: f.key, status: f.status });

/** Green = where the functionality lives now. Migrated: A green / B grey. Not migrated: the other way round. */
function tones(status: MigrationStatus): { src: Presence; tgt: Presence } {
  if (DONE.includes(status)) return { src: 'off', tgt: 'on' };
  if (status === 'PARTIALLY_MIGRATED') return { src: 'on', tgt: 'partial' };
  return { src: 'on', tgt: 'off' };
}

function buildRows(mappings: Mapping[], targets: Feature[]): Row[] {
  const used = new Set<string>();
  const rows: Row[] = mappings.map((m) => {
    const tgt = m.candidates.map((c) => toItem(c.feature));
    tgt.forEach((t) => used.add(t.id));
    const hasTarget = tgt.length > 0 && m.relation_type !== 'NO_EQUIVALENT';
    const t = tones(m.source_feature.status);
    return {
      id: m.id,
      capability: m.source_feature.business_capability || OTHER,
      kind: hasTarget ? 'mapped' : 'no-equivalent',
      mapping: m,
      src: [toItem(m.source_feature)],
      tgt: hasTarget ? tgt : [],
      srcTone: t.src,
      tgtTone: hasTarget ? t.tgt : 'plain',
    };
  });
  for (const f of targets) {
    if (used.has(f.id) || !f.active) continue;
    rows.push({
      id: `t-${f.id}`, capability: f.business_capability || OTHER, kind: 'target-only', src: [],
      tgt: [{ id: f.id, name: f.name, key: f.key, status: f.status }], srcTone: 'plain', tgtTone: 'plain',
    });
  }
  return rows;
}

const isDone = (r: Row) => !!r.mapping && DONE.includes(r.mapping.source_feature.status);

export function ComparePage() {
  const { projectId, source, target, dashboard } = useProject();
  const [params, setParams] = useSearchParams();
  const selected = params.get('open');
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const mode = (params.get('show') as Mode) || 'all';
  const capability = params.get('capability') ?? '';
  const q = (params.get('q') ?? '').toLowerCase();
  const analysisId = dashboard?.latest_analysis?.id;

  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const sources = useAsync(
    () => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)),
    [source?.id, analysisId],
  );
  const targets = useAsync(
    () => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)),
    [target?.id, analysisId],
  );
  /** Full feature records (with their components) of both sides, for the expanded row. */
  const featureById = useMemo(
    () => new Map([...(sources.data?.items ?? []), ...(targets.data?.items ?? [])].map((f): [string, Feature] => [f.id, f])),
    [sources.data, targets.data],
  );

  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    if (k !== 'page' && k !== 'open') next.delete('page'); // a changed filter starts again from the first page
    setParams(next, { replace: true });
  };

  const rows = useMemo(
    () => (mappings.data ? buildRows(mappings.data.items, targets.data?.items ?? []) : []),
    [mappings.data, targets.data],
  );
  const capabilities = useMemo(() => [...new Set(rows.map((r) => r.capability))].sort(), [rows]);

  const visible = rows.filter((r) => {
    if (capability && r.capability !== capability) return false;
    if (mode === 'todo' && (r.kind === 'target-only' || isDone(r))) return false;
    if (mode === 'done' && !isDone(r)) return false;
    if (q && ![...r.src, ...r.tgt].some((i) => i.name.toLowerCase().includes(q) || i.key?.toLowerCase().includes(q))) return false;
    return true;
  });

  /** All matching rows by area (group headers show totals for the whole area, not just the current page). */
  const allGroups = useMemo(() => {
    const g = new Map<string, Row[]>();
    visible.forEach((r) => g.set(r.capability, [...(g.get(r.capability) ?? []), r]));
    return [...g.entries()].sort(([a], [b]) => a.localeCompare(b, 'en'));
  }, [visible]);

  const flat = useMemo(() => allGroups.flatMap(([, list]) => list), [allGroups]);
  const pages = Math.max(1, Math.ceil(flat.length / PAGE_ROWS));
  const page = Math.min(Math.max(1, Number(params.get('page')) || 1), pages);
  const groups = useMemo(() => {
    const g = new Map<string, Row[]>();
    flat.slice((page - 1) * PAGE_ROWS, page * PAGE_ROWS).forEach((r) => g.set(r.capability, [...(g.get(r.capability) ?? []), r]));
    return [...g.entries()];
  }, [flat, page]);
  const groupOf = useMemo(() => new Map(allGroups), [allGroups]);

  const mapped = rows.filter((r) => r.kind !== 'target-only');
  const stats = {
    total: mapped.length,
    done: mapped.filter(isDone).length,
    missing: rows.filter((r) => r.kind === 'no-equivalent').length,
    extra: rows.filter((r) => r.kind === 'target-only').length,
  };
  const srcName = source?.name ?? 'Source';
  const tgtName = target?.name ?? 'Target';

  const toggle = (cap: string) => setCollapsed((s) => {
    const n = new Set(s);
    if (!n.delete(cap)) n.add(cap);
    return n;
  });

  const error = mappings.error ?? targets.error;
  const loaded = !!mappings.data;

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('compare')}
        subtitle="Features of both applications side by side. Green means the feature works here now; grey means it is not there (yet) or no longer needs to be maintained."
        context={<AppsContext source={srcName} target={tgtName} analysis={dashboard?.latest_analysis} />}
        actions={<PresenceLegend />}
      />

      {loaded && (
        <StatGroup label="Summary">
          <StatCard value={stats.done} of={stats.total} label={`migrated from ${srcName}`} tone="ok" to="?show=done" />
          <StatCard value={stats.total - stats.done} label="to migrate" to="?show=todo" />
          <StatCard value={stats.missing} label="with no equivalent" tone={stats.missing ? 'bad' : undefined} />
          <StatCard value={stats.extra} label={`only in ${tgtName}`} />
        </StatGroup>
      )}

      <FilterBar
        search={<SearchField value={params.get('q') ?? ''} onChange={(v) => setParam('q', v)} placeholder="Search features, e.g. export" />}
        status={<Select label="Status" value={mode} onChange={(v) => setParam('show', v === 'all' ? null : v)}
                        options={[['all', 'All'], ['todo', 'To migrate'], ['done', 'Migrated']]} />}
        area={<Select label="Area" value={capability} onChange={(v) => setParam('capability', v)}
                      options={[['', 'All'], ...capabilities.map((c): [string, string] => [c, c])]} />}
        count={loaded && `${flat.length} ${flat.length === 1 ? 'row' : 'rows'}`}
        actions={(
          <button className="btn ghost" onClick={() => setCollapsed(collapsed.size ? new Set() : new Set(allGroups.map(([c]) => c)))}>
            {collapsed.size ? 'Expand all' : 'Collapse all'}
          </button>
        )}
      />

      <ErrorNote error={error} />
      {(mappings.loading || targets.loading) && !loaded && <Loading />}
      {loaded && rows.length === 0 && (
        <Empty icon="compare" title="No analysis results"><p>Run an analysis on the Overview page to see the comparison.</p></Empty>
      )}
      {loaded && rows.length > 0 && flat.length === 0 && <Empty icon="compare" title="Nothing matches the filters"><p>Change or clear the filters.</p></Empty>}

      {groups.length > 0 && (
        <div className="cmp" role="table" aria-label={`Feature comparison of ${srcName} and ${tgtName}`}>
          <div className="cmp-cols" role="row">
            <span role="columnheader"><span className="side side-B">B</span> {srcName} <small>source</small></span>
            <span aria-hidden />
            <span role="columnheader"><span className="side side-A">A</span> {tgtName} <small>target</small></span>
          </div>

          {groups.map(([cap, pageList]) => {
            const open = !collapsed.has(cap);
            const list = groupOf.get(cap) ?? pageList;
            const dist: Record<string, number> = {};
            list.forEach((r) => r.mapping && (dist[r.mapping.source_feature.status] = (dist[r.mapping.source_feature.status] ?? 0) + 1));
            const done = list.filter(isDone).length;
            const total = list.filter((r) => r.mapping).length;
            return (
              <section key={cap} className="cmp-group">
                <button className="cmp-group-head" aria-expanded={open} onClick={() => toggle(cap)}>
                  <Icon name={open ? 'chevronDown' : 'forward'} size={16} />
                  <strong>{cap}</strong>
                  <span className="small muted">{total ? `${done}/${total} migrated` : 'only in ' + tgtName}</span>
                  <span className="cmp-group-bar"><StatusBar dist={dist} /></span>
                </button>
                {open && pageList.map((r) => (
                  <CompareRow key={r.id} row={r}
                              selected={selected === r.id} onSelect={() => setParam('open', r.id)} />
                ))}
              </section>
            );
          })}
        </div>
      )}
      <Pager page={page} total={flat.length} limit={PAGE_ROWS} onPage={(p) => setParam('page', p > 1 ? String(p) : null)} />
      <RowDrawer row={rows.find((r) => r.id === selected)} projectId={projectId} srcName={srcName} tgtName={tgtName}
                 featureById={featureById} onClose={() => setParam('open', null)} onChanged={mappings.reload} />
    </div>
  );
}

function Cell({ items, tone, side, empty }: { items: Item[]; tone: Presence; side: 'B' | 'A'; empty: string }) {
  if (!items.length) {
    return <div className="cmp-cell tone-none" role="cell"><span className="muted">{empty}</span></div>;
  }
  return (
    <div className={`cmp-cell tone-${tone}`} role="cell">
      {items.map((i) => (
        <div key={i.id} className="cmp-item">
          <span className="cmp-name">{i.name}</span>
          <span className="cmp-badges">
            {side === 'B' && i.status && <Pill kind="status" value={i.status} />}
            {i.key && <span className="small mono muted">{i.key}</span>}
          </span>
        </div>
      ))}
    </div>
  );
}

/** Services, endpoints and other components of one feature, as discovered by the analysis. */
function ComponentsList({ side, name, appName, features }: { side: 'B' | 'A'; name: string; appName: string; features: Feature[] }) {
  const comp = (f: Feature) => f.components ?? {};
  const list = (f: Feature, k: string): any[] => (Array.isArray(comp(f)[k]) ? comp(f)[k] : []);
  const label = (x: any) => (typeof x === 'string' ? x : x?.name ?? x?.type ?? x?.topic ?? x?.path ?? JSON.stringify(x));
  return (
    <div className="cmp-comp">
      <div className="cmp-comp-head"><span className={`side side-${side}`}>{side}</span> <strong>{appName}</strong></div>
      {features.length === 0 && <span className="muted small">{name}</span>}
      {features.map((f) => {
        const services = list(f, 'services');
        const endpoints = list(f, 'api_endpoints');
        const routes = list(f, 'frontend_routes');
        const entities = list(f, 'data_entities');
        const integrations = list(f, 'integrations');
        const tests = list(f, 'tests');
        const empty = !services.length && !endpoints.length && !routes.length && !entities.length && !integrations.length && !tests.length;
        return (
          <div key={f.id} className="cmp-comp-feature">
            {features.length > 1 && <strong className="small">{f.name}</strong>}
            {empty && <span className="muted small">No components discovered.</span>}
            {services.length > 0 && (
              <div className="cmp-comp-row"><h4>Services</h4><span className="row-wrap">{services.map((s) => <Tag key={label(s)}>{label(s)}</Tag>)}</span></div>
            )}
            {endpoints.length > 0 && (
              <div className="cmp-comp-row"><h4>Endpoints</h4>
                <ul>{endpoints.map((e, i) => (
                  <li key={i}><span className="mini-badge">{e.method}</span> <code>{e.path}</code>
                    {e.service && <span className="muted small"> · {e.service}</span>}
                    {e.secured === false && <span className="muted small"> · not secured</span>}</li>
                ))}</ul>
              </div>
            )}
            {routes.length > 0 && (
              <div className="cmp-comp-row"><h4>UI routes</h4>
                <ul>{routes.map((r, i) => <li key={i}><code>{r.path}</code>{r.component && <span className="muted small"> · {r.component}</span>}</li>)}</ul>
              </div>
            )}
            {entities.length > 0 && (
              <div className="cmp-comp-row"><h4>Data</h4>
                <ul>{entities.map((e, i) => <li key={i}>{label(e)}{e.table && <span className="muted small"> · table <code>{e.table}</code></span>}</li>)}</ul>
              </div>
            )}
            {integrations.length > 0 && (
              <div className="cmp-comp-row"><h4>Integrations</h4>
                <ul>{integrations.map((x, i) => <li key={i}>{label(x)}</li>)}</ul>
              </div>
            )}
            {tests.length > 0 && (
              <div className="cmp-comp-row"><h4>Tests</h4>
                <ul>{tests.map((t, i) => <li key={i}>{label(t)}</li>)}</ul>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function CompareRow({ row, selected, onSelect }: {
  row: Row; selected: boolean; onSelect: () => void;
}) {
  const m = row.mapping;
  return (
    <div className={`cmp-row ${selected ? 'is-selected' : ''}`} role="row">
      <button className="cmp-hit" aria-pressed={selected} aria-haspopup="dialog" onClick={onSelect}
              aria-label={`${row.src[0]?.name ?? row.tgt[0]?.name}: show relation details`} />
      <Cell items={row.src} tone={row.srcTone} side="B" empty={TERMS.noEquivalent} />
      <div className="cmp-link" role="cell" aria-hidden={!m}>
        {m ? (
          <>
            <span className="cmp-line" />
            <Tag tone={row.kind === 'no-equivalent' ? 'bad' : undefined}>{RELATION_LABEL[m.relation_type]}</Tag>
            <span className="cmp-line" />
          </>
        ) : <span className="cmp-line dashed" />}
      </div>
      <Cell items={row.tgt} tone={row.tgtTone} side="A" empty={TERMS.noEquivalent} />
    </div>
  );
}

/** One row of the comparison: the relation, the components on both sides and the requirement with its decision. */
function RowDrawer({ row, projectId, srcName, tgtName, featureById, onClose, onChanged }: {
  row?: Row; projectId: string; srcName: string; tgtName: string; featureById: Map<string, Feature>;
  onClose: () => void; onChanged: () => void;
}) {
  const full = (items: Item[]) => items.map((i) => featureById.get(i.id)).filter((f): f is Feature => !!f);
  const m = row?.mapping;
  const pending = m && (m.review_status === 'PENDING' || m.review_status === 'NEEDS_REVIEW');
  const title = row && (row.src.length && row.tgt.length
    ? <>{row.src[0].name} &rarr; {row.tgt.map((t) => t.name).join(', ')}</>
    : (row.src[0] ?? row.tgt[0])?.name);
  return (
    <Drawer open={!!row} onClose={onClose} wide title={title ?? 'Relation'}
            subtitle={row && <>
              {m && <Pill kind="status" value={m.source_feature.status} />}
              {m && <Tag tone={row.kind === 'no-equivalent' ? 'bad' : undefined}>{RELATION_LABEL[m.relation_type]}</Tag>}
              {!m && <Tag>Only in {tgtName}</Tag>}
              {m && row.kind !== 'no-equivalent' && <Confidence value={m.confidence} />}
              {pending && <Pill kind="review" value={m.review_status} />}
              {m && m.open_gaps > 0 && <span className="count neu">{m.open_gaps} open {m.open_gaps === 1 ? 'gap' : 'gaps'}</span>}
            </>}
            footer={m && <Link className="btn ghost" to={`/p/${projectId}/mapping?open=${m.id}`}>Mapping, evidence and decision &rsaquo;</Link>}>
      {row && (
        <div className="stack">
          {m && <CoverageStrip coverage={m.coverage} compact />}
          {m?.rationale && <p className="small">{m.rationale}</p>}
          <DrawerSection title="Components" icon="architecture" bare>
            <div className="cmp-comp-grid">
              {row.src.length > 0 && <ComponentsList side="B" appName={srcName} name={row.src[0].name} features={full(row.src)} />}
              {row.tgt.length > 0 && <ComponentsList side="A" appName={tgtName} name={row.tgt[0].name} features={full(row.tgt)} />}
            </div>
          </DrawerSection>
          {m?.requirement && <RequirementPanel key={m.requirement.id} requirementId={m.requirement.id} onChanged={onChanged} />}
        </div>
      )}
    </Drawer>
  );
}
