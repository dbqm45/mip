import { ReactNode, useState } from 'react';
import { api, AssessmentOutcome, RequirementDecisionBody, RequirementDecisionType, RequirementDetail, TransformationType } from '../api';
import { useAsync, useExpertRole } from '../hooks';
import { REQUIREMENT_DECISION_LABEL, TERMS, TRANSFORMATION_HINT, TRANSFORMATION_LABEL, fmtDate, shortSha } from '../labels';
import { ExitFacts } from './ExitFacts';
import { DrawerFooter, ErrorNote, Loading, Pill, Tag } from './ui';

/** Migration requirement of one source feature: what must happen to it, how far the target meets it, and who decided. */

const ACCEPTABLE: AssessmentOutcome[] = ['EQUIVALENT', 'EQUIVALENT_WITH_APPROVED_DEVIATIONS'];
const TYPES = Object.keys(TRANSFORMATION_LABEL).filter((t) => t !== 'RETIRED_BY_DESIGN') as TransformationType[];

function actionsFor(r: RequirementDetail): RequirementDecisionType[] {
  switch (r.lifecycle_state) {
    case 'DRAFT': return ['APPROVE_REQUIREMENT', 'RETIRE_BY_DESIGN', 'WITHDRAW_REQUIREMENT'];
    case 'APPROVED':
    case 'NEEDS_REVIEW': {
      const a: RequirementDecisionType[] = r.outcome === 'PARTIAL' ? ['ACCEPT_DEVIATION'] : [];
      return [...(r.lifecycle_state === 'NEEDS_REVIEW' ? ['APPROVE_REQUIREMENT' as const] : []), 'ACCEPT_ASSESSMENT', ...a,
        r.blocker ? 'UNBLOCK' : 'BLOCK', 'RETIRE_BY_DESIGN', 'WITHDRAW_REQUIREMENT'];
    }
    case 'SATISFIED':
    case 'WITHDRAWN': return ['REOPEN'];
    default: return [];
  }
}

export function RequirementPanel({ requirementId, onChanged, inline }: {
  requirementId: string; onChanged: () => void;
  /** the decisions in place, not in the drawer's footer (a panel whose footer holds another decision) */
  inline?: boolean;
}) {
  const detail = useAsync(() => api.requirement(requirementId), [requirementId]);
  const r = detail.data;
  return (
    <section className="req" aria-label="Migration requirement">
      <h4>Migration requirement</h4>
      <ErrorNote error={detail.error} />
      {!r && detail.loading && <Loading />}
      {r && <Body r={r} inline={inline} onDone={() => { detail.reload(); onChanged(); }} />}
    </section>
  );
}

const InPlace = ({ children }: { children: ReactNode }) => <div className="row-wrap">{children}</div>;

// What only a domain expert may decide (the server refuses it for anybody else).
const EXPERT_ONLY: RequirementDecisionType[] = ['APPROVE_REQUIREMENT', 'WITHDRAW_REQUIREMENT', 'ACCEPT_DEVIATION', 'RETIRE_BY_DESIGN'];

function Body({ r, onDone, inline }: { r: RequirementDetail; onDone: () => void; inline?: boolean }) {
  const Foot = inline ? InPlace : DrawerFooter;
  const expert = useExpertRole();
  const [action, setAction] = useState<RequirementDecisionType>();
  const [comment, setComment] = useState('');
  const [impact, setImpact] = useState('');
  const [type, setType] = useState<TransformationType>(r.transformation_type === 'RETIRED_BY_DESIGN' ? 'REIMPLEMENTATION' : r.transformation_type);
  const [criteria, setCriteria] = useState(r.acceptance_criteria.join('\n'));
  const [owner, setOwner] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();

  const acceptable = !!r.outcome && ACCEPTABLE.includes(r.outcome);
  const needsComment = action && ['WITHDRAW_REQUIREMENT', 'ACCEPT_DEVIATION', 'RETIRE_BY_DESIGN', 'BLOCK'].includes(action);
  const canSubmit = !!action && !busy && (!needsComment || comment.trim()) && (action !== 'RETIRE_BY_DESIGN' || impact.trim());

  const reset = () => { setAction(undefined); setComment(''); setImpact(''); setOwner(''); setError(undefined); };
  const submit = async () => {
    if (!action) return;
    const body: RequirementDecisionBody = { decision: action, comment: comment.trim() || undefined };
    if (action === 'APPROVE_REQUIREMENT') {
      body.transformation_type = type;
      body.acceptance_criteria = criteria.split('\n').map((c) => c.trim()).filter(Boolean);
    }
    if (action === 'RETIRE_BY_DESIGN') body.impact = impact.trim();
    if (action === 'BLOCK' && owner.trim()) body.needs_input_from = owner.trim();
    setBusy(true);
    try { await api.decideRequirement(r.id, body); reset(); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };

  return (
    <div className="req-body">
      <ExitFacts r={r} onDone={onDone} />
      <div className="row-wrap">
        <Pill kind="requirement" value={r.lifecycle_state} />
        <Pill kind="requirementStatus" value={r.migration_status} title="Derived from mapping, gaps and tests; never set by hand" />
        <Tag title={TRANSFORMATION_HINT[r.transformation_type]}>
          {TRANSFORMATION_LABEL[r.transformation_type]}{r.transformation_proposed ? ' (proposed)' : ''}
        </Tag>
        {r.outcome && <Pill kind="outcome" value={r.outcome} title="The tool's proposal; a person accepts it" />}
        {r.open_gaps > 0 && <Tag tone="bad">{r.open_gaps} open {r.open_gaps === 1 ? 'gap' : 'gaps'}</Tag>}
      </div>
      {r.outcome_rationale && <p className="small">{r.outcome_rationale}</p>}
      {r.lifecycle_state === 'NEEDS_REVIEW' && (
        <p className="note inline">The assessment changed after it was accepted. Review it and approve or accept again.</p>
      )}
      {r.blocker && <p className="small"><strong>Blocked:</strong> {r.blocker}{r.needs_input_from && ` (waiting for ${r.needs_input_from})`}</p>}
      {r.retirement && (
        <p className="small"><strong>Marked as {TERMS.intentionalDifference.toLowerCase()}</strong> by {r.retirement.decided_by}: {r.retirement.reason}. Impact: {r.retirement.impact}</p>
      )}
      {r.acceptance_criteria.length > 0 && (
        <div><span className="small muted">Acceptance criteria</span><ul className="small">{r.acceptance_criteria.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
      )}
      {r.deviations.length > 0 && (
        <div><span className="small muted">Accepted deviations</span>
          <ul className="small">{r.deviations.map((d, i) => <li key={i}>{d.category && <Tag>{d.category}</Tag>} {d.comment} <span className="muted">· {d.decided_by}</span></li>)}</ul>
        </div>
      )}
      {r.approved_by && <p className="small muted">Approved by {r.approved_by} ({fmtDate(r.approved_at)})</p>}

      <ErrorNote error={error} />
      {!action ? (
        <Foot>
          {[...actionsFor(r)].reverse().map((a) => (
            <button key={a} className={`btn small ${a === 'APPROVE_REQUIREMENT' || a === 'ACCEPT_ASSESSMENT' ? 'primary' : 'ghost'}`}
                    disabled={(a === 'ACCEPT_ASSESSMENT' && !acceptable) || (EXPERT_ONLY.includes(a) && !expert.allowed)}
                    title={a === 'ACCEPT_ASSESSMENT' && !acceptable ? 'Only an equivalent assessment can be accepted'
                      : EXPERT_ONLY.includes(a) ? expert.why : undefined}
                    onClick={() => (a === 'ACCEPT_ASSESSMENT' || a === 'UNBLOCK' || a === 'REOPEN' ? void quick(a) : setAction(a))}>
              {REQUIREMENT_DECISION_LABEL[a]}
            </button>
          ))}
        </Foot>
      ) : (
        <div className="req-form">
          <strong>{REQUIREMENT_DECISION_LABEL[action]}</strong>
          {action === 'APPROVE_REQUIREMENT' && (
            <>
              <label className="field"><span>How does the feature change?</span>
                <select value={type} onChange={(e) => setType(e.target.value as TransformationType)}>
                  {TYPES.map((t) => <option key={t} value={t}>{TRANSFORMATION_LABEL[t]} — {TRANSFORMATION_HINT[t]}</option>)}
                </select>
              </label>
              <label className="field"><span>Acceptance criteria (one per line)</span>
                <textarea rows={3} value={criteria} onChange={(e) => setCriteria(e.target.value)} />
              </label>
            </>
          )}
          <label className="field">
            <span>{needsComment ? 'Justification (required)' : 'Comment (optional)'}</span>
            <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} />
          </label>
          {action === 'RETIRE_BY_DESIGN' && (
            <label className="field"><span>Impact on users and dependants (required)</span>
              <textarea rows={2} value={impact} onChange={(e) => setImpact(e.target.value)} />
            </label>
          )}
          {action === 'BLOCK' && (
            <label className="field"><span>Waiting for (person or team)</span>
              <input value={owner} onChange={(e) => setOwner(e.target.value)} />
            </label>
          )}
          <Foot>
            <button className="btn ghost small" onClick={reset}>Cancel</button>
            <button className="btn primary small" disabled={!canSubmit} onClick={submit}>Save decision</button>
          </Foot>
        </div>
      )}

      {r.assessments.length > 0 && (
        <details className="req-history">
          <summary className="small">Assessment history ({r.assessments.length})</summary>
          <ul className="small">
            {r.assessments.map((a) => (
              <li key={a.id}>
                <Pill kind="outcome" value={a.outcome} /> {fmtDate(a.created_at)}
                {a.superseded_by ? <span className="muted"> · superseded</span> : <span className="muted"> · current</span>}
                <span className="muted"> · B {shortSha(a.source_commits[0])} → A {shortSha(a.target_commits[0])}</span>
                {a.rationale && <div className="muted">{a.rationale}</div>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {r.decisions.length > 0 && (
        <details className="req-history">
          <summary className="small">Decisions ({r.decisions.length})</summary>
          <ul className="small">
            {r.decisions.map((d) => (
              <li key={d.id}><strong>{REQUIREMENT_DECISION_LABEL[d.decision] ?? d.decision}</strong> · {d.reviewer} · {fmtDate(d.created_at)}
                {d.comment && <div className="muted">{d.comment}</div>}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );

  async function quick(a: RequirementDecisionType) {
    setBusy(true);
    try { await api.decideRequirement(r.id, { decision: a }); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  }
}
