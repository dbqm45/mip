import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Decision, Gap, MappingDetail, Repository, RequirementDecisionType, RequirementDetail, VerificationRun } from '../api';
import { useAsync, useExpertRole, useShortcuts } from '../hooks';
import {
  DECISION_EFFECT, DECISION_LABEL, DIMENSIONS, DIMENSION_LABEL, fmtTokens, fmtUsd, gapTitle, REQUIREMENT_DECISION_LABEL, stateOf, STATUS_LABEL, TERMS,
} from '../labels';
import { RequirementPanel } from './RequirementPanel';
import {
  Drawer, DrawerSection, ErrorNote, EvidencePairs, Loading, PairRow, Pill, TimelineCards, TimelineEntry,
} from './ui';
import { VerificationBox } from '../pages/Features';
import { useProject } from '../pages/ProjectLayout';

/**
 * One panel for one feature of B, opened the same way from every screen (Features, Decisions, Readiness): what A has
 * for it (Summary), what the switch-off asks about it (Exit plan), and where it was found in the code (Evidence). The
 * decision that waits for a person stays at the bottom of every tab, with what each choice does.
 */

export type FeatureTab = 'summary' | 'exit' | 'evidence';
const TABS: [FeatureTab, string][] = [['summary', 'Summary'], ['exit', 'Exit plan'], ['evidence', 'Evidence']];
const PENDING = ['PENDING', 'NEEDS_REVIEW'];
const MAPPING_CHOICES: Decision[] = ['ACCEPT_MAPPING', 'DIFFERENT_BY_DESIGN', 'REJECT_MAPPING'];
const ACCEPTABLE = ['EQUIVALENT', 'EQUIVALENT_WITH_APPROVED_DEVIATIONS'];

export function FeaturePanel({ mappingId, onClose, onChanged, tab: firstTab = 'summary' }: {
  mappingId: string | null; onClose: () => void; onChanged?: () => void; tab?: FeatureTab;
}) {
  const [tab, setTab] = useState<FeatureTab>(firstTab);
  const [detail, setDetail] = useState<MappingDetail>();
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState('');
  const expert = useExpertRole();
  const shownAt = useRef(Date.now()); // the effort of a review is the time from opening to the decision

  useEffect(() => {
    setDetail(undefined); setError(undefined); setComment(''); setTab(firstTab);
    if (mappingId) api.mapping(mappingId).then((d) => { shownAt.current = Date.now(); setDetail(d); }).catch(setError);
  }, [mappingId]); // eslint-disable-line react-hooks/exhaustive-deps

  const reqId = detail?.requirement?.id;
  const requirement = useAsync(() => (reqId ? api.requirement(reqId) : Promise.resolve(undefined)), [reqId]);
  const reload = () => {
    if (mappingId) api.mapping(mappingId).then(setDetail).catch(setError);
    requirement.reload();
    onChanged?.();
  };

  const pending = !!detail && PENDING.includes(detail.review_status);
  const decide = async (decision: Decision) => {
    if (!mappingId) return;
    setBusy(true); setError(undefined);
    try {
      const spent = Math.min(3600, Math.round((Date.now() - shownAt.current) / 1000));
      const d = await api.review(mappingId, { decision, comment: comment.trim() || undefined, spent_seconds: spent });
      shownAt.current = Date.now();
      setDetail(d); setComment(''); requirement.reload(); onChanged?.();
    } catch (e) { setError(e as Error); }
    setBusy(false);
  };
  const decideRequirement = async (decision: RequirementDecisionType, r: RequirementDetail) => {
    setBusy(true); setError(undefined);
    try {
      await api.decideRequirement(r.id, decision === 'APPROVE_REQUIREMENT'
        ? { decision, transformation_type: r.transformation_type, acceptance_criteria: r.acceptance_criteria }
        : { decision });
      reload();
    } catch (e) { setError(e as Error); }
    setBusy(false);
  };

  useShortcuts({
    a: () => void decide('ACCEPT_MAPPING'),
    r: () => void decide('REJECT_MAPPING'),
    n: () => void decide('NEEDS_REVIEW'),
    ...(expert.allowed ? { d: () => void decide('DIFFERENT_BY_DESIGN') } : {}),
  }, pending && !busy);

  const f = detail?.source_feature;
  const r = requirement.data;
  const waits = pending ? 'mapping' : r?.lifecycle_state === 'DRAFT' ? 'approve' : undefined;

  return (
    <Drawer open={!!mappingId} onClose={onClose} wide title={f?.name ?? 'Feature'}
            subtitle={f && <>
              <Pill kind="status" value={f.status} />
              {waits && <Pill kind="queue" value={waits} />}
              <span className="small muted">{f.business_capability ?? TERMS.noDomain}</span>
            </>}
            footer={detail && <Decide detail={detail} r={r} pending={pending} busy={busy} comment={comment} setComment={setComment}
                                      expert={expert} decide={decide} decideRequirement={decideRequirement} showExit={() => setTab('exit')} />}>
      {detail && (
        <nav className="views small" aria-label="Feature details">
          {TABS.map(([t, label]) => (
            <button key={t} type="button" aria-pressed={tab === t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{label}</button>
          ))}
        </nav>
      )}
      <ErrorNote error={error} />
      {!detail && !error && <Loading />}
      {detail && tab === 'summary' && <Summary d={detail} />}
      {detail && tab === 'exit' && (reqId
        ? <RequirementPanel key={reqId} requirementId={reqId} inline onChanged={reload} />
        : <p className="muted">Nothing is asked about this feature for the switch-off yet. It appears here after the next analysis.</p>)}
      {detail && tab === 'evidence' && <EvidenceTab d={detail} />}
    </Drawer>
  );
}

/** Summary: where the feature stands in A, layer by layer, what differs, and the gaps that are open. */
function Summary({ d }: { d: MappingDetail }) {
  const { projectId } = useProject();
  const f = d.source_feature;
  const gaps = useAsync(() => api.gaps(projectId, { feature_id: f.id, status: 'OPEN,IN_PROGRESS', limit: 20 }), [d.id]);
  const a = d.relation_type !== 'NO_EQUIVALENT' ? d.candidates : [];
  const layers = DIMENSIONS.filter((x) => d.coverage[x] && d.coverage[x] !== 'NOT_APPLICABLE');
  const part = layers.filter((x) => d.coverage[x] === 'PARTIAL').map((x) => DIMENSION_LABEL[x]);
  const none = layers.filter((x) => d.coverage[x] === 'NONE').map((x) => DIMENSION_LABEL[x]);
  const list: Gap[] = gaps.data?.items ?? [];
  return (
    <div className="stack">
      <div>
        <PairRow status={f.status} b={{ name: f.name, sub: f.key }}
                 a={a.length ? { name: a.map((c) => c.feature.name).join(', '), sub: a[0].feature.key } : undefined}
                 none={f.status === 'DIFFERENT_BY_DESIGN' ? 'Left out of A on purpose' : TERMS.noEquivalent} />
        {a.length > 0 && <p className="small muted fp-sure">The tool is {Math.round(d.confidence * 100)}% sure these two are the same feature.</p>}
      </div>
      {layers.length > 0 && (
        <DrawerSection title="Layer by layer" bare>
          <div className="row-wrap">{layers.map((x) => <Pill key={x} kind="coverage" value={d.coverage[x]} label={DIMENSION_LABEL[x]} />)}</div>
        </DrawerSection>
      )}
      {d.findings.length > 0 ? (
        <DrawerSection title="What differs" bare>
          <ul className="fp-boxes tone-pr">
            {d.findings.map((x, i) => (
              <li key={i}>
                <strong>{DIMENSION_LABEL[x.dimension] ?? x.dimension} · {stateOf('severity', x.severity).label.toLowerCase()} severity</strong>
                <span>{x.description}</span>
                {x.intentional_difference_suspected && <span className="small">It may be on purpose: if so, mark it as by design.</span>}
              </li>
            ))}
          </ul>
        </DrawerSection>
      ) : (part.length > 0 || none.length > 0) && (
        <DrawerSection title="What is not in A yet" bare>
          <ul className="fp-boxes tone-wa">
            <li>
              {part.length > 0 && <span><strong>Partly in A:</strong> {part.join(', ')}</span>}
              {none.length > 0 && <span><strong>Not in A yet:</strong> {none.join(', ')}</span>}
            </li>
          </ul>
        </DrawerSection>
      )}
      {list.length > 0 && (
        <DrawerSection title={`Open gaps · ${gaps.data?.total ?? list.length}`} bare>
          <ul className="fp-list">
            {list.slice(0, 3).map((g) => (
              <li key={g.id}>
                <Pill kind="severity" value={g.severity} />
                <Link className="grow" to={`/p/${projectId}/gaps?open=${g.id}`}>{gapTitle(g.title)}</Link>
                <span className="small muted">{stateOf('gap', g.status).label}</span>
              </li>
            ))}
            {(gaps.data?.total ?? 0) > 3 && <li><Link className="link small" to={`/p/${projectId}/gaps?feature=${f.id}`}>and {(gaps.data?.total ?? 0) - 3} more in Gaps</Link></li>}
          </ul>
        </DrawerSection>
      )}
    </div>
  );
}

/** Evidence: where the tool found the feature in the code, why it paired the two, the tests of A and who decided what. */
function EvidenceTab({ d }: { d: MappingDetail }) {
  const { target } = useProject();
  const a = d.relation_type !== 'NO_EQUIVALENT' ? d.candidates[0]?.feature : undefined;
  const repos = useAsync(() => (target ? api.repositories(target.id) : Promise.resolve([] as Repository[])), [target?.id]);
  const [runs, setRuns] = useState<VerificationRun[]>([]);
  const loadRuns = () => { if (a) api.featureVerifications(a.id).then(setRuns).catch(() => undefined); };
  useEffect(loadRuns, [a?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const u = d.llm_usage;
  return (
    <div className="stack">
      <p className="small muted">For the people who know the code. Name in the tool: <code>{d.source_feature.key}</code></p>
      <EvidencePairs
        left={d.source_evidence}
        right={Object.values(d.target_evidence).flat()}
        leftEmpty={<p className="muted">No place in the code: this finding cannot be treated as fact.</p>}
        rightEmpty={<p className="muted">Nothing found in A.</p>}
      />
      {(d.rationale || d.candidates[0]?.reason) && (
        <DrawerSection title="Why the tool paired them">
          {d.candidates[0]?.reason && <p className="small">{d.candidates[0].reason}</p>}
          {d.rationale && <p className="small">{d.rationale}</p>}
          {a && <p className="small">It is {Math.round(d.confidence * 100)}% sure.</p>}
          {u && <p className="small muted mono">{u.model} · {fmtTokens(u.total_tokens)} tokens · {fmtUsd(u.cost_usd)}</p>}
        </DrawerSection>
      )}
      {a && (
        <>
          <p className="small muted">A passing test on A is what turns {STATUS_LABEL.IMPLEMENTED} into {STATUS_LABEL.FUNCTIONALLY_VERIFIED}.</p>
          <VerificationBox featureId={a.id} repos={repos.data ?? []} runs={runs} onRun={loadRuns} />
        </>
      )}
      {d.decisions.length > 0 && (
        <DrawerSection title="Decisions on this pair" bare>
          <TimelineCards entries={d.decisions.map((x): TimelineEntry => {
            const s = stateOf('decision', x.decision);
            return { id: x.id, at: x.created_at, tone: s.tone, icon: s.icon, title: s.label, subtitle: x.reviewer, detail: x.comment };
          })} />
        </DrawerSection>
      )}
    </div>
  );
}

/** The decision that waits for a person, at the bottom of every tab: the question, the choices and what each one does. */
function Decide({ detail, r, pending, busy, comment, setComment, expert, decide, decideRequirement, showExit }: {
  detail: MappingDetail; r?: RequirementDetail; pending: boolean; busy: boolean; comment: string; setComment: (v: string) => void;
  expert: { allowed: boolean; why: string | undefined }; decide: (d: Decision) => void;
  decideRequirement: (d: RequirementDecisionType, r: RequirementDetail) => void; showExit: () => void;
}) {
  if (pending) {
    const a = detail.candidates.map((c) => c.feature.name).join(', ');
    return (
      <div className="decide">
        <p><strong>Your decision.</strong> {a ? <>Is {a} the right counterpart in A?</> : <>Is it right that A has nothing for this?</>}</p>
        <label className="sr-only" htmlFor="decide-why">Why (needed for {TERMS.intentionalDifference})</label>
        <input id="decide-why" value={comment} onChange={(e) => setComment(e.target.value)}
               placeholder={`Why? Needed for ${TERMS.intentionalDifference}, e.g. confirmed with the owner`} />
        <div className="row-wrap">
          {MAPPING_CHOICES.map((c) => (
            <button key={c} type="button" className={`btn small ${c === 'ACCEPT_MAPPING' ? 'primary' : c === 'REJECT_MAPPING' ? 'ghost' : ''}`}
                    disabled={busy || (c === 'DIFFERENT_BY_DESIGN' && (!expert.allowed || !comment.trim()))}
                    title={c === 'DIFFERENT_BY_DESIGN' ? expert.why ?? (comment.trim() ? undefined : 'Say why first') : undefined}
                    onClick={() => decide(c)}>
              {DECISION_LABEL[c]}
            </button>
          ))}
          <button type="button" className="btn small ghost" disabled={busy} onClick={() => decide('NEEDS_REVIEW')}>{DECISION_LABEL.NEEDS_REVIEW}</button>
        </div>
        <p className="decide-effects">
          {MAPPING_CHOICES.map((c) => <span key={c}><strong>{DECISION_LABEL[c]}:</strong> {DECISION_EFFECT[c]} </span>)}
        </p>
      </div>
    );
  }
  if (!r) return null;
  const quick = r.lifecycle_state === 'DRAFT' ? 'APPROVE_REQUIREMENT'
    : (r.lifecycle_state === 'APPROVED' || r.lifecycle_state === 'NEEDS_REVIEW') && r.outcome && ACCEPTABLE.includes(r.outcome) ? 'ACCEPT_ASSESSMENT' : undefined;
  if (!quick) return null;
  const expertOnly = quick === 'APPROVE_REQUIREMENT';
  return (
    <div className="decide">
      <p><strong>Your decision.</strong> {quick === 'APPROVE_REQUIREMENT'
        ? <>The tool found: {STATUS_LABEL[detail.source_feature.status]}. Is that right?</>
        : <>The tool says A does what B does. Do you agree?</>}</p>
      <div className="row-wrap">
        <button type="button" className="btn small primary" disabled={busy || (expertOnly && !expert.allowed)} title={expertOnly ? expert.why : undefined}
                onClick={() => decideRequirement(quick, r)}>{quick === 'APPROVE_REQUIREMENT' ? 'Confirm' : REQUIREMENT_DECISION_LABEL[quick]}</button>
        <button type="button" className="btn small ghost" onClick={showExit}>Other choices</button>
      </div>
      <p className="decide-effects"><span><strong>{quick === 'APPROVE_REQUIREMENT' ? 'Confirm' : REQUIREMENT_DECISION_LABEL[quick]}:</strong> {DECISION_EFFECT[quick]}</span>
        {' '}<span><strong>Other choices</strong> ({TERMS.intentionalDifference.toLowerCase()}, blocked, left out) are on the Exit plan tab.</span></p>
    </div>
  );
}
