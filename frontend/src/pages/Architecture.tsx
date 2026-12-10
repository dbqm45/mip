import type { Presence } from '../labels';
import { useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api, Feature, Mapping, MigrationStatus } from '../api';
import { useAsync } from '../hooks';
import { AppsContext, DataList, Drawer, Empty, ErrorNote, Loading, PageHeader, Pill, PresenceLegend, RowMain, Section, SideMark, Tag } from '../components/ui';
import { pageTitle, useProject } from './ProjectLayout';

/** Architecture detail (comparison level 3): services of B and A with the migration state of the features they carry. */

type Side = 'B' | 'A';

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

interface Node {
  id: string;
  side: Side;
  name: string;
  features: Feature[];
  migrated: number;
  tone: Presence;
}
interface Edge { from: string; to: string; weight: number }

const DONE: MigrationStatus[] = ['IMPLEMENTED', 'FUNCTIONALLY_VERIFIED', 'DIFFERENT_BY_DESIGN'];
const servicesOf = (f: Feature): string[] => (Array.isArray(f.components?.services) ? f.components.services : []);

const NODE_W = 300;
const NODE_H = 64;
const GAP = 14;
const PAD = 16;
const X_B = 20;
const X_A = 680;

/** Same colour language as the comparison view: green = works here now, grey = not here / migrated away. */
function build(source: Feature[], target: Feature[], mappings: Mapping[]) {
  const doneSrc = new Set(source.filter((f) => DONE.includes(f.status)).map((f) => f.id));
  const mappedTo = new Map<string, Set<string>>(); // target feature id -> source feature ids
  mappings.forEach((m) => {
    if (m.relation_type === 'NO_EQUIVALENT') return;
    m.candidates.forEach((c) => {
      const s = mappedTo.get(c.feature.id) ?? new Set<string>();
      s.add(m.source_feature.id);
      mappedTo.set(c.feature.id, s);
    });
  });

  const group = (list: Feature[], side: Side) => {
    const g = new Map<string, Feature[]>();
    list.filter((f) => f.active).forEach((f) => {
      const names = servicesOf(f);
      (names.length ? names : ['(no service)']).forEach((n) => g.set(n, [...(g.get(n) ?? []), f]));
    });
    return [...g.entries()].sort(([a], [b]) => a.localeCompare(b, 'en')).map(([name, features]): Node => {
      let migrated: number;
      let tone: Presence;
      if (side === 'B') {
        migrated = features.filter((f) => doneSrc.has(f.id)).length;
        tone = migrated === features.length ? 'off' : migrated > 0 ? 'partial' : 'on';
      } else {
        const fed = features.filter((f) => mappedTo.has(f.id));
        migrated = fed.filter((f) => [...(mappedTo.get(f.id) ?? [])].some((s) => doneSrc.has(s))).length;
        tone = fed.length === 0 ? 'plain' : migrated === features.length ? 'on' : migrated > 0 ? 'partial' : 'off';
      }
      return { id: `${side}:${name}`, side, name, features, migrated, tone };
    });
  };

  const nodesB = group(source, 'B');
  const nodesA = group(target, 'A');
  const bySrcFeature = new Map<string, string[]>();
  nodesB.forEach((n) => n.features.forEach((f) => bySrcFeature.set(f.id, [...(bySrcFeature.get(f.id) ?? []), n.id])));
  const byTgtFeature = new Map<string, string[]>();
  nodesA.forEach((n) => n.features.forEach((f) => byTgtFeature.set(f.id, [...(byTgtFeature.get(f.id) ?? []), n.id])));

  const weights = new Map<string, number>();
  mappings.forEach((m) => {
    if (m.relation_type === 'NO_EQUIVALENT') return;
    (bySrcFeature.get(m.source_feature.id) ?? []).forEach((from) => {
      m.candidates.forEach((c) => (byTgtFeature.get(c.feature.id) ?? []).forEach((to) => {
        const k = `${from}|${to}`;
        weights.set(k, (weights.get(k) ?? 0) + 1);
      }));
    });
  });
  const edges: Edge[] = [...weights.entries()].map(([k, weight]) => {
    const [from, to] = k.split('|');
    return { from, to, weight };
  });
  return { nodesB, nodesA, edges };
}

export function ArchitecturePage() {
  const { projectId, source, target, dashboard } = useProject();
  const analysisId = dashboard?.latest_analysis?.id;
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const selected = params.get('open') ?? undefined;
  const setSelected = (id?: string) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };

  const srcFeatures = useAsync(() => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)), [source?.id, analysisId]);
  const tgtFeatures = useAsync(() => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)), [target?.id, analysisId]);
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const outside = useAsync(() => api.notAnalysed(projectId), [projectId, analysisId]);

  const loaded = !!(srcFeatures.data && tgtFeatures.data && mappings.data);
  const model = useMemo(
    () => (loaded ? build(srcFeatures.data!.items, tgtFeatures.data!.items, mappings.data!.items) : undefined),
    [loaded, srcFeatures.data, tgtFeatures.data, mappings.data],
  );
  const error = srcFeatures.error ?? tgtFeatures.error ?? mappings.error;
  const srcName = source?.name ?? 'Source';
  const tgtName = target?.name ?? 'Target';

  const rows = model ? Math.max(model.nodesB.length, model.nodesA.length) : 0;
  const height = PAD * 2 + rows * (NODE_H + GAP) - GAP;
  const pos = new Map<string, { x: number; y: number }>();
  model?.nodesB.forEach((n, i) => pos.set(n.id, { x: X_B, y: PAD + i * (NODE_H + GAP) }));
  model?.nodesA.forEach((n, i) => pos.set(n.id, { x: X_A, y: PAD + i * (NODE_H + GAP) }));
  const all = model ? [...model.nodesB, ...model.nodesA] : [];
  const picked = all.find((n) => n.id === selected);
  const related = new Set<string>(
    selected && model ? model.edges.filter((e) => e.from === selected || e.to === selected).flatMap((e) => [e.from, e.to]) : [],
  );

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('architecture')}
        subtitle="Services of both applications with the features they carry. A line means features of the service on the left are mapped to features of the service on the right; thicker lines carry more features. Select a service for details."
        context={<AppsContext source={srcName} target={tgtName} />}
        actions={<PresenceLegend none="No mapped feature" />}
      />

      <ErrorNote error={error} />
      {!loaded && !error && <Loading />}
      {loaded && all.length === 0 && (
        <Empty icon="architecture" title="No services discovered"><p>Run an analysis on the Overview page to see the architecture.</p></Empty>
      )}

      {model && all.length > 0 && (
        <div className="arch">
          <div className="cmp-cols">
            <span><span className="side side-B">B</span> {srcName} <small>source</small></span>
            <span aria-hidden />
            <span><span className="side side-A">A</span> {tgtName} <small>target</small></span>
          </div>
          <svg className="arch-svg" viewBox={`0 0 1000 ${height}`} role="group" aria-label="Service architecture diagram">
            {model.edges.map((e) => {
              const a = pos.get(e.from);
              const b = pos.get(e.to);
              if (!a || !b) return null;
              const x1 = a.x + NODE_W;
              const y1 = a.y + NODE_H / 2;
              const x2 = b.x;
              const y2 = b.y + NODE_H / 2;
              const mid = (x1 + x2) / 2;
              const active = !selected || e.from === selected || e.to === selected;
              return (
                <path key={`${e.from}|${e.to}`} className={`arch-edge ${active ? '' : 'dim'}`}
                      d={`M${x1} ${y1} C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`}
                      strokeWidth={Math.min(1.5 + e.weight, 8)}>
                  <title>{`${e.weight} mapped ${e.weight === 1 ? 'feature' : 'features'}`}</title>
                </path>
              );
            })}
            {all.map((n) => {
              const p = pos.get(n.id)!;
              const on = n.id === selected;
              const dim = !!selected && !on && !related.has(n.id);
              return (
                <g key={n.id} className={`arch-node tone-${n.tone} ${on ? 'is-selected' : ''} ${dim ? 'dim' : ''}`}
                   transform={`translate(${p.x} ${p.y})`} tabIndex={0} role="button" aria-pressed={on} aria-haspopup="dialog"
                   aria-label={`${n.name}: ${n.features.length} features, ${n.migrated} migrated`}
                   onClick={() => setSelected(on ? undefined : n.id)}
                   onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setSelected(on ? undefined : n.id))}>
                  <rect width={NODE_W} height={NODE_H} rx="12" />
                  <text x="16" y="27" className="arch-name">{n.name.length > 30 ? `${n.name.slice(0, 29)}…` : n.name}</text>
                  <text x="16" y="48" className="arch-sub">
                    {n.side === 'B'
                      ? `${n.migrated}/${n.features.length} features migrated`
                      : `${n.features.length} ${n.features.length === 1 ? 'feature' : 'features'}${n.tone === 'plain' ? ' · only in A' : ''}`}
                  </text>
                </g>
              );
            })}
          </svg>

        </div>
      )}

      {outside.data && outside.data.systems.length > 0 && (
        <Section title="Not analysed" count={outside.data.systems.length}
                 hint="systems and teams outside the scan that features depend on; the tool cannot say whether they are ready">
          <DataList
            label="Systems and teams that were not analysed, and the features that depend on them"
            columns={[{ width: 'minmax(0, 1fr)' }, { width: '220px' }, { width: '210px', end: true }]}
            rows={outside.data.systems}
            rowKey={(s) => s.name}
            cells={(s) => [
              <RowMain title={s.name} meta={s.features.map((f) => f.feature).join(', ')} />,
              <Tag>Not analysed</Tag>,
              s.at_risk > 0 ? <Tag tone="wa">{s.at_risk} of {plural(s.count, 'feature')} at risk</Tag> : <Tag tone="ok">{plural(s.count, 'feature')} depend{s.count === 1 ? 's' : ''} on it</Tag>,
            ]}
          />
        </Section>
      )}

      <Drawer open={!!picked} onClose={() => setSelected()} title={picked?.name ?? 'Service'}
              subtitle={picked && <>
                <SideMark side={picked.side} />
                <Tag>{picked.side === 'B' ? srcName : tgtName}</Tag>
                <span className="count neu">{picked.features.length} {picked.features.length === 1 ? 'feature' : 'features'}</span>
                {picked.side === 'B' && <span className="small muted">{picked.migrated} migrated</span>}
              </>}>
        {picked && (
          <DataList
            label={`Features of ${picked.name}`}
            columns={[{ label: 'Feature', width: 'minmax(0, 1fr)' }, { label: 'Status', width: '170px', end: true }]}
            rows={picked.features}
            rowKey={(f) => f.id}
            rowTitle={() => (picked.side === 'B' ? 'Open its mapping' : 'Open the feature')}
            onOpen={(f) => navigate(picked.side === 'B'
              ? `/p/${projectId}/features/layers?q=${encodeURIComponent(f.name)}`
              : `/p/${projectId}/features?side=A&open=${f.id}`)}
            cells={(f) => [<RowMain title={f.name} meta={<span className="mono">{f.key}</span>} />, <Pill kind="status" value={f.status} />]}
          />
        )}
      </Drawer>
    </div>
  );
}
