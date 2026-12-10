import { ReactNode, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, Feature, FeatureRef, Mapping, MigrationStatus } from '../api';
import { useAsync } from '../hooks';
import {
  Empty, ErrorNote, Loading, PageHeader, PairRow, SearchField, Segmented, Select, SideMark, StateKey, StatusBar, Tag,
} from '../components/ui';
import { DIMENSIONS, DIMENSION_LABEL, STATUS_LABEL, TERMS } from '../labels';
import { FeaturePanel } from '../components/FeaturePanel';
import { Icon } from '../components/icons';
import { pageTitle, useProject } from './ProjectLayout';

/** Features, side by side (FR-09): each feature of B (left) and what A has for it (right), by area; what is covered folds away. */

/** Which features a tab shows: what is left to do, one state, everything covered, or all. */
type Show = 'todo' | 'covered' | 'all' | 'NOT_STARTED' | 'PARTIALLY_MIGRATED' | 'REQUIRES_REVIEW' | 'DIFFERENT_BY_DESIGN';

interface Item { id: string; name: string; key?: string; status?: MigrationStatus }
interface Row {
  id: string;
  capability: string;
  kind: 'mapped' | 'no-equivalent' | 'target-only';
  mapping?: Mapping;
  src: Item[];
  tgt: Item[];
}

const OTHER = TERMS.noArea;
/** What is left to do, in the order to look at it: nothing in A, A differs, A does part. */
const LEFT: MigrationStatus[] = ['NOT_STARTED', 'REQUIRES_REVIEW', 'PARTIALLY_MIGRATED'];
const COVERED: MigrationStatus[] = ['FUNCTIONALLY_VERIFIED', 'IMPLEMENTED'];
const RANK: MigrationStatus[] = [...LEFT, ...COVERED, 'DIFFERENT_BY_DESIGN', 'IDENTIFIED'];

const toItem = (f: FeatureRef): Item => ({ id: f.id, name: f.name, key: f.key, status: f.status });
const statusOf = (r: Row): MigrationStatus => r.mapping?.source_feature.status ?? 'IDENTIFIED';
const shows = (show: Show, st: MigrationStatus) =>
  show === 'all' || (show === 'todo' ? LEFT.includes(st) : show === 'covered' ? COVERED.includes(st) : st === show);

function buildRows(mappings: Mapping[], targets: Feature[]): Row[] {
  const used = new Set<string>();
  const rows: Row[] = mappings.map((m) => {
    const tgt = m.candidates.map((c) => toItem(c.feature));
    tgt.forEach((t) => used.add(t.id));
    const hasTarget = tgt.length > 0 && m.relation_type !== 'NO_EQUIVALENT';
    return {
      id: m.id, capability: m.source_feature.business_capability || OTHER, kind: hasTarget ? 'mapped' : 'no-equivalent',
      mapping: m, src: [toItem(m.source_feature)], tgt: hasTarget ? tgt : [],
    };
  });
  for (const f of targets) {
    if (used.has(f.id) || !f.active) continue;
    rows.push({ id: `t-${f.id}`, capability: f.business_capability || OTHER, kind: 'target-only', src: [], tgt: [toItem(f)] });
  }
  return rows;
}

/** Where a feature lives, in words: the first service of its components ("in customer-service"). */
export function where(f?: Feature): string | undefined {
  const services: unknown[] = Array.isArray(f?.components?.services) ? f!.components.services : [];
  const name = services.map((x) => (typeof x === 'string' ? x : (x as { name?: string })?.name)).find((x) => x && !/frontend|web|ui/i.test(x));
  return name ? `in ${name}` : undefined;
}

/** The one line under a pair: what differs (the first finding), or which layers are only partly or not yet in A. */
export function noteOf(m?: Mapping): ReactNode {
  if (!m) return null;
  const st = m.source_feature.status;
  if (st === 'REQUIRES_REVIEW' && m.findings[0]) {
    return <span><strong>{DIMENSION_LABEL[m.findings[0].dimension] ?? m.findings[0].dimension}:</strong> {m.findings[0].description}</span>;
  }
  if (st === 'PARTIALLY_MIGRATED') {
    const layers = (c: string) => DIMENSIONS.filter((d) => m.coverage[d] === c).map((d) => DIMENSION_LABEL[d]).join(', ');
    const part = layers('PARTIAL'), none = layers('NONE');
    return <span>{part && <><strong>Partly in A:</strong> {part}</>}{part && none && ' · '}{none && <><strong>Not in A yet:</strong> {none}</>}</span>;
  }
  return null;
}

export function ComparePage() {
  const { projectId, source, target, dashboard } = useProject();
  const [params, setParams] = useSearchParams();
  const selected = params.get('open');
  const [unfolded, setUnfolded] = useState<Set<string>>(new Set());
  const show = (params.get('show') as Show) || 'todo';
  const capability = params.get('capability') ?? '';
  const q = (params.get('q') ?? '').toLowerCase();
  const analysisId = dashboard?.latest_analysis?.id;

  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const sources = useAsync(() => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)), [source?.id, analysisId]);
  const targets = useAsync(() => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)), [target?.id, analysisId]);
  /** Full feature records (with their components) of both sides. */
  const featureById = useMemo(
    () => new Map([...(sources.data?.items ?? []), ...(targets.data?.items ?? [])].map((f): [string, Feature] => [f.id, f])),
    [sources.data, targets.data],
  );

  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };

  const rows = useMemo(() => (mappings.data ? buildRows(mappings.data.items, targets.data?.items ?? []) : []), [mappings.data, targets.data]);
  const capabilities = useMemo(() => [...new Set(rows.map((r) => r.capability))].sort(), [rows]);
  const found = rows.filter((r) => (!capability || r.capability === capability)
    && (!q || [...r.src, ...r.tgt].some((i) => i.name.toLowerCase().includes(q) || i.key?.toLowerCase().includes(q))));
  const ofB = found.filter((r) => r.kind !== 'target-only');
  const count = (sh: Show) => ofB.filter((r) => shows(sh, statusOf(r))).length;

  const areas = useMemo(() => {
    const g = new Map<string, Row[]>();
    found.forEach((r) => g.set(r.capability, [...(g.get(r.capability) ?? []), r]));
    return [...g.entries()].sort(([a], [b]) => a.localeCompare(b, 'en'));
  }, [found]);

  const srcName = source?.name ?? 'Source';
  const tgtName = target?.name ?? 'Target';
  const error = mappings.error ?? targets.error;
  const loaded = !!mappings.data;
  const fold = (cap: string) => setUnfolded((s) => { const n = new Set(s); if (!n.delete(cap)) n.add(cap); return n; });
  const pair = (r: Row) => {
    const st = statusOf(r);
    const a = r.tgt[0];
    return (
      <PairRow key={r.id} status={st} selected={selected === r.id} onOpen={() => setParam('open', r.id)}
               b={{ name: r.src[0].name, sub: where(featureById.get(r.src[0].id)) }}
               a={a && { name: r.tgt.map((t) => t.name).join(', '), sub: where(featureById.get(a.id)) }}
               none={st === 'DIFFERENT_BY_DESIGN' ? 'Left out of A on purpose' : TERMS.noEquivalent}
               note={noteOf(r.mapping)} />
    );
  };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('features')}
        subtitle="Every feature of B and what A offers for it. What is covered is folded away."
        actions={<SearchField value={params.get('q') ?? ''} onChange={(v) => setParam('q', v)} placeholder="Find a feature" label="Find a feature" />}
      />

      <div className="row-between">
        <Segmented label="Show" value={show} onChange={(v) => setParam('show', v === 'todo' ? null : v)} options={[
          { value: 'todo', label: 'Left to do', count: count('todo') },
          { value: 'NOT_STARTED', label: STATUS_LABEL.NOT_STARTED, count: count('NOT_STARTED') },
          { value: 'PARTIALLY_MIGRATED', label: STATUS_LABEL.PARTIALLY_MIGRATED, count: count('PARTIALLY_MIGRATED') },
          { value: 'REQUIRES_REVIEW', label: STATUS_LABEL.REQUIRES_REVIEW, count: count('REQUIRES_REVIEW') },
          { value: 'covered', label: 'Covered', count: count('covered') },
          { value: 'DIFFERENT_BY_DESIGN', label: STATUS_LABEL.DIFFERENT_BY_DESIGN, count: count('DIFFERENT_BY_DESIGN') },
          { value: 'all', label: 'All', count: ofB.length },
        ]} />
        <Select label={TERMS.area} value={capability} onChange={(v) => setParam('capability', v || null)}
                options={[['', 'All'], ...capabilities.map((c): [string, string] => [c, c])]} />
      </div>
      <StateKey meanings />

      <ErrorNote error={error} />
      {(mappings.loading || targets.loading) && !loaded && <Loading />}
      {loaded && rows.length === 0 && (
        <Empty icon="compare" title="No analysis results"><p>Run an analysis on the Overview page to compare the two applications.</p></Empty>
      )}
      {loaded && rows.length > 0 && found.length === 0 && <Empty icon="compare" title="No feature matches"><p>Change or clear the search.</p></Empty>}

      {areas.length > 0 && (
        <div className="cmp" aria-label={`Features of ${srcName} and what ${tgtName} has for them`}>
          <div className="cmp-cols" aria-hidden>
            <span><SideMark side="B" /> <strong>{srcName}</strong> {ofB.length} features</span>
            <span />
            <span><SideMark side="A" /> <strong>{tgtName}</strong> {targets.data?.items.filter((f) => f.active).length ?? 0} features</span>
          </div>
          {areas.map(([cap, list]) => {
            const fromB = list.filter((r) => r.kind !== 'target-only').sort((x, y) => RANK.indexOf(statusOf(x)) - RANK.indexOf(statusOf(y)));
            const onlyA = list.filter((r) => r.kind === 'target-only');
            const dist: Record<string, number> = {};
            fromB.forEach((r) => { dist[statusOf(r)] = (dist[statusOf(r)] ?? 0) + 1; });
            const shown = fromB.filter((r) => shows(show, statusOf(r)));
            const rest = show === 'todo' ? fromB.filter((r) => !shows(show, statusOf(r))) : [];
            const restCovered = rest.filter((r) => COVERED.includes(statusOf(r))).length;
            const restByDesign = rest.filter((r) => statusOf(r) === 'DIFFERENT_BY_DESIGN').length;
            const restWords = [restCovered ? `${restCovered} covered` : '', restByDesign ? `${restByDesign} by design` : ''].filter(Boolean).join(' and ');
            const open = unfolded.has(cap);
            if (!fromB.length) {
              if (show !== 'todo' && show !== 'all') return null;
              return (
                <section key={cap} className="panel cmp-area is-only-a" aria-label={cap}>
                  <button type="button" className="fold" aria-expanded={open} onClick={() => fold(cap)}>
                    <Icon name={open ? 'chevronDown' : 'forward'} size={16} />{cap}
                  </button>
                  <span className="small muted">{onlyA.length} {onlyA.length === 1 ? 'feature' : 'features'} only in A. Nothing to migrate.</span>
                  <Tag><Icon name="plus" size={12} /> New in A</Tag>
                  {open && <ul className="cmp-only-a">{onlyA.map((r) => <li key={r.id}><SideMark side="A" /> {r.tgt[0].name}</li>)}</ul>}
                </section>
              );
            }
            if (!shown.length && !rest.length) return null;
            return (
              <section key={cap} className="panel cmp-area" aria-label={cap}>
                <div className="cmp-area-head">
                  <span className="cmp-area-title"><h2>{cap}</h2><span>{fromB.filter((r) => LEFT.includes(statusOf(r))).length} of {fromB.length} left to do</span></span>
                  <StateKey dist={dist} />
                </div>
                <StatusBar dist={dist} label={cap} />
                {shown.length ? shown.map(pair) : <p className="small muted">Nothing left to do in this area.</p>}
                {rest.length > 0 && (
                  <div className="cmp-more">
                    <button type="button" className="fold small" aria-expanded={open} onClick={() => fold(cap)}>
                      <Icon name={open ? 'chevronDown' : 'forward'} size={15} />{open ? 'Hide' : 'Show'} {restWords}
                    </button>
                    {open && rest.map(pair)}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
      <FeaturePanel mappingId={rows.some((r) => r.id === selected && r.mapping) ? selected : null}
                    onClose={() => setParam('open', null)} onChanged={mappings.reload} />
    </div>
  );
}
