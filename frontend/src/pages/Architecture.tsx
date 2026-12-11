import { useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, Feature, Mapping, MigrationStatus } from '../api';
import { useAsync } from '../hooks';
import { Drawer, Empty, ErrorNote, Loading, PageHeader, PairRow, Pill, SideMark, StateDot, StateKey, StatusBar, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * Architecture: what each application is built with, and which services carry each area in B and where that work lives in A.
 * It follows the features: a service appears where its features are.
 */

type Side = 'B' | 'A';
interface StackSide { repositories: number; services: { name: string; kind: string; framework: string | null }[]; frameworks: Record<string, number>; languages: Record<string, number>; integrations: Record<string, number> }

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const services = (f?: Feature): string[] => (Array.isArray(f?.components?.services) ? f!.components.services : []);
/** The service that does the work of a feature: its first service that is not a frontend. */
const backend = (f?: Feature) => services(f).find((s) => !/frontend/i.test(s)) ?? services(f)[0] ?? '';
const COVERED: MigrationStatus[] = ['FUNCTIONALLY_VERIFIED', 'IMPLEMENTED'];

/** The state of a group of features, for the line between B and A: all by design, all missing, all covered, or partly. */
function stateOfGroup(statuses: MigrationStatus[]): MigrationStatus {
  if (statuses.every((s) => s === 'DIFFERENT_BY_DESIGN')) return 'DIFFERENT_BY_DESIGN';
  if (statuses.every((s) => s === 'NOT_STARTED')) return 'NOT_STARTED';
  if (statuses.every((s) => COVERED.includes(s))) return statuses.every((s) => s === 'FUNCTIONALLY_VERIFIED') ? 'FUNCTIONALLY_VERIFIED' : 'IMPLEMENTED';
  return 'PARTIALLY_MIGRATED';
}

function StackCard({ side, name, stack }: { side: Side; name: string; stack?: StackSide }) {
  const chips = (o: Record<string, number> = {}) => Object.entries(o).map(([k, n]) => (
    <span key={k} className="chip is-static"><code>{k}</code><span className="muted">{n}</span></span>
  ));
  return (
    <section className="panel stack-card" aria-label={name}>
      <h2><SideMark side={side} />{name}</h2>
      {stack ? (
        <>
          <p className="small muted">{plural(stack.repositories, 'repository', 'repositories')} · {plural(stack.services.length, 'service')}</p>
          <dl className="facts is-rows">
            <div><dt>Frameworks</dt><dd><span className="chips">{chips(stack.frameworks)}</span></dd></div>
            <div><dt>Files by language</dt><dd><span className="chips">{chips(stack.languages)}</span></dd></div>
            {Object.keys(stack.integrations ?? {}).length > 0 && <div><dt>Integrations</dt><dd><span className="chips">{chips(stack.integrations)}</span></dd></div>}
          </dl>
        </>
      ) : <p className="small muted">Shown after an analysis.</p>}
    </section>
  );
}

export function ArchitecturePage() {
  const { projectId, source, target, dashboard } = useProject();
  const analysisId = dashboard?.latest_analysis?.id;
  const [params, setParams] = useSearchParams();
  const open = params.get('open');
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };

  const run = useAsync(() => (analysisId ? api.analysis(analysisId) : Promise.resolve(undefined)), [analysisId]);
  const srcFeatures = useAsync(() => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)), [source?.id, analysisId]);
  const tgtFeatures = useAsync(() => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)), [target?.id, analysisId]);
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const workflow = useAsync(() => api.assessmentWorkflow(projectId), [projectId, analysisId]);
  const outside = useAsync(() => api.notAnalysed(projectId), [projectId, analysisId]);

  const arch = run.data?.summary?.architecture as { source?: StackSide; target?: StackSide } | undefined;
  const framework = useMemo(() => new Map([...(arch?.source?.services ?? []), ...(arch?.target?.services ?? [])].map((s) => [s.name, s.framework ?? ''])), [arch]);
  const sub = (names: string[]) => [...new Set(names.map((n) => framework.get(n)).filter(Boolean))].join(' · ') || undefined;

  const model = useMemo(() => {
    if (!srcFeatures.data || !tgtFeatures.data || !mappings.data) return undefined;
    const byId = new Map([...srcFeatures.data.items, ...tgtFeatures.data.items].map((f): [string, Feature] => [f.id, f]));
    const pairOf = new Map<string, Mapping>(mappings.data.items.map((m) => [m.source_feature.id, m]));
    const fromB = srcFeatures.data.items.filter((f) => f.active);
    const areas = [...new Set(fromB.map((f) => f.business_capability ?? TERMS.noDomain))].sort((a, b) => a.localeCompare(b, 'en'));
    const rows = areas.map((area) => {
      const list = fromB.filter((f) => (f.business_capability ?? TERMS.noDomain) === area);
      const inA = list.flatMap((f) => {
        const m = pairOf.get(f.id);
        return m && m.relation_type !== 'NO_EQUIVALENT' ? m.candidates.map((c) => backend(byId.get(c.feature.id))) : [];
      });
      const statuses = list.map((f) => f.status);
      return {
        area, b: [...new Set(list.map(backend).filter(Boolean))], a: [...new Set(inA.filter(Boolean))], status: stateOfGroup(statuses),
        covered: statuses.filter((s) => COVERED.includes(s)).length, total: list.length,
      };
    });
    // what A has that nothing in B points to, by its area
    const paired = new Set(mappings.data.items.flatMap((m) => m.candidates.map((c) => c.feature.id)));
    const onlyA = new Map<string, string[]>();
    tgtFeatures.data.items.filter((f) => f.active && !paired.has(f.id))
      .forEach((f) => { const k = f.business_capability ?? TERMS.noDomain; onlyA.set(k, [...(onlyA.get(k) ?? []), backend(f)]); });
    return { rows, onlyA: [...onlyA.entries()].map(([area, list]) => ({ area, a: [...new Set(list.filter(Boolean))] })), fromB, byId, pairOf };
  }, [srcFeatures.data, tgtFeatures.data, mappings.data]);

  // the screens of the two frontends, from the step that compares what users can do
  const journey = workflow.data?.steps.find((s) => s.key === 'journey');
  const fact = (label: string) => journey?.facts.find((f) => f.label === label)?.value;
  const front = (side?: StackSide) => side?.services.find((s) => s.kind === 'frontend')?.name;
  const frontB = front(arch?.source), frontA = front(arch?.target);

  const error = srcFeatures.error ?? tgtFeatures.error ?? mappings.error;
  const srcName = source?.name ?? 'Application B';
  const tgtName = target?.name ?? 'Application A';

  // the panel of a service of B: its features, how far they are covered, and the services of A they land in
  const picked = open && model ? model.fromB.filter((f) => backend(f) === open) : [];
  const dist: Record<string, number> = {};
  picked.forEach((f) => { dist[f.status] = (dist[f.status] ?? 0) + 1; });
  const lands = model ? [...new Set(picked.flatMap((f) => {
    const m = model.pairOf.get(f.id);
    return m && m.relation_type !== 'NO_EQUIVALENT' ? m.candidates.map((c) => backend(model.byId.get(c.feature.id))) : [];
  }).filter(Boolean))] : [];

  return (
    <div className="page">
      <PageHeader title={pageTitle('architecture')} subtitle="Which services carry each domain in B, and where that work lives in A." />

      <ErrorNote error={error} />
      {!model && !error && <Loading />}
      {model && model.fromB.length === 0 && (
        <Empty icon="architecture" title="No services found yet"><p>Run an analysis on the Overview page to see the architecture.</p></Empty>
      )}

      {model && model.fromB.length > 0 && (
        <>
          <div className="stack-grid">
            <StackCard side="B" name={srcName} stack={arch?.source} />
            <StackCard side="A" name={tgtName} stack={arch?.target} />
          </div>

          <section className="panel arch-areas" aria-labelledby="by-area">
            <div className="arch-areas-head">
              <h2 id="by-area">Services by domain</h2>
              <span className="small muted">Follows the features: a service appears where its features are.</span>
            </div>
            {model.rows.map((r) => (
              <div key={r.area} className="arch-area">
                <h3>{r.area}</h3>
                <PairRow status={r.status} selected={!!r.b[0] && open === r.b[0]} onOpen={r.b[0] ? () => setOpen(r.b[0]) : undefined}
                         b={{ name: r.b.join(' + ') || 'No service', sub: sub(r.b) }}
                         a={r.a.length ? { name: r.a.join(' + '), sub: sub(r.a) } : undefined}
                         none={r.status === 'DIFFERENT_BY_DESIGN' ? 'Left out of A on purpose' : 'No service in A'}
                         label={<Pill kind="status" value={r.status} label={r.status === 'DIFFERENT_BY_DESIGN' ? undefined : `${r.covered} of ${r.total} covered`} />} />
              </div>
            ))}
            {frontB && (
              <div className="arch-area">
                <h3>User interface</h3>
                <PairRow status={frontA ? 'PARTIALLY_MIGRATED' : 'NOT_STARTED'} b={{ name: frontB, sub: sub([frontB]) }}
                         a={frontA ? { name: frontA, sub: sub([frontA]) } : undefined} none="No frontend in A"
                         label={fact('screens in a') != null && fact('screens in b') != null
                           ? <Pill kind="status" value={frontA ? 'PARTIALLY_MIGRATED' : 'NOT_STARTED'} label={`${fact('screens in a')} screens for ${fact('screens in b')}`} />
                           : undefined} />
              </div>
            )}
            {model.onlyA.map((r) => (
              <div key={r.area} className="arch-area">
                <h3>{r.area}</h3>
                <PairRow status="IDENTIFIED" bNone="Not in B" a={{ name: r.a.join(' + ') || 'No service', sub: sub(r.a) }}
                         label={<Tag><Icon name="plus" size={12} /> New in A</Tag>} />
              </div>
            ))}
          </section>
        </>
      )}

      {outside.data && outside.data.systems.length > 0 && (
        <section className="decide-group" aria-labelledby="outside">
          <div className="decide-group-head"><h2 id="outside">Not analysed</h2><span>systems and teams outside the scan that features depend on; the tool cannot say whether they are ready</span></div>
          <div className="panel table-panel">
            <table className="table">
              <thead><tr><th>System or team</th><th>Features that depend on it</th><th className="actions">At risk</th></tr></thead>
              <tbody>
                {outside.data.systems.map((s) => (
                  <tr key={s.name}>
                    <td><strong>{s.name}</strong></td>
                    <td className="small">{s.features.map((f) => f.feature).join(', ')}</td>
                    <td className="actions">{s.at_risk > 0 ? <Tag tone="wa">{s.at_risk} of {plural(s.count, 'feature')}</Tag> : <span className="muted">None</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <Drawer open={!!open && picked.length > 0} onClose={() => setOpen(null)} title={open ?? 'Service'}
              subtitle={<>
                <SideMark side="B" /><Tag>Service in B</Tag>
                <span className="small muted">{plural(picked.length, 'feature')} · {picked.filter((f) => COVERED.includes(f.status)).length} covered in A</span>
              </>}
              footer={<Link className="btn" to={`/p/${projectId}/features`}>Open in Features<Icon name="forward" size={16} /></Link>}>
        <div className="stack">
          <div className="stack-tight">
            <StatusBar dist={dist} size="large" label={`Features of ${open}`} />
            <StateKey dist={dist} />
          </div>
          <section>
            <h3 className="section-h">Lands in A</h3>
            {lands.length
              ? <span className="chips">{lands.map((s) => <span key={s} className="chip is-static is-node"><SideMark side="A" /><code>{s}</code></span>)}</span>
              : <p className="small muted">Nothing in A carries these features yet.</p>}
          </section>
          <section>
            <h3 className="section-h">Features in this service · {picked.length}</h3>
            <ul className="fp-list">
              {picked.map((f) => (
                <li key={f.id}>
                  <StateDot kind="status" value={f.status} />
                  <Link className="grow strong" to={`/p/${projectId}/features/list?open=${f.id}`}>{f.name}</Link>
                  <code className="ellipsis muted">{f.key}</code>
                  <Pill kind="status" value={f.status} />
                </li>
              ))}
            </ul>
          </section>
        </div>
      </Drawer>
    </div>
  );
}
