import { useState } from 'react';
import { api, Question, QuestionWeight, RequirementDecisionBody, RequirementDetail, SunsetBlocker } from '../api';
import { useExpertRole } from '../hooks';
import { fmtDate, fmtDay, REQUIREMENT_DECISION_LABEL, stateOf } from '../labels';
import { ErrorNote, Pill, Tag } from './ui';
import { FeatureUsage } from './FeatureUsage';
import { FeatureUsers } from './FeatureUsers';
import { Prerequisites } from './Prerequisites';
import { Variants } from './Variants';

/**
 * What the exit asks about one feature: can it move and why, who owns it, does it stop the switch-off, is it in scope,
 * and what is still asked of whom. Every change is a recorded decision or question; the verdict is derived by the server.
 */

type Outcome = 'EQUIVALENT' | 'EQUIVALENT_WITH_APPROVED_DEVIATIONS' | 'PARTIAL' | 'NOT_EQUIVALENT';
const OUTCOMES: Outcome[] = ['EQUIVALENT', 'EQUIVALENT_WITH_APPROVED_DEVIATIONS', 'PARTIAL', 'NOT_EQUIVALENT'];

type Mode =
  | { kind: 'owner' | 'sunset' | 'scope' | 'ask' | 'assess' | 'edit' }
  | { kind: 'answer' | 'drop'; id: string }
  | undefined;

/** Where the owner of a feature was taken from: a person's entry beats a table, and a table beats the file of a repository. */
const OWNER_SOURCE: Record<string, string> = {
  CODEOWNERS: 'from the CODEOWNERS file of its repository', IMPORT: 'from the inventory table', MANUAL: 'set by a person',
};

const SUNSET_CHOICES: [SunsetBlocker, string][] = [
  ['YES', 'Yes: it stops the switch-off'], ['NO', 'No: the switch-off can go on without it'], ['UNKNOWN', 'Not known yet'],
];

export function ExitFacts({ r, onDone }: { r: RequirementDetail; onDone: () => void }) {
  const expert = useExpertRole();
  const [mode, setMode] = useState<Mode>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [comment, setComment] = useState('');
  const [team, setTeam] = useState(r.owner_team ?? '');
  const [certainty, setCertainty] = useState<'CONFIRMED' | 'PROBABLE'>(r.owner_certainty === 'CONFIRMED' ? 'CONFIRMED' : 'PROBABLE');
  const [sunset, setSunset] = useState<SunsetBlocker>(r.sunset_blocker);
  const [text, setText] = useState('');
  const [askedOf, setAskedOf] = useState('');
  const [weight, setWeight] = useState<QuestionWeight>('BLOCKING');
  const [due, setDue] = useState('');
  const [ref, setRef] = useState('');
  const [answer, setAnswer] = useState('');
  const [source, setSource] = useState('');
  const [outcome, setOutcome] = useState<Outcome>('EQUIVALENT');
  const [fName, setFName] = useState(r.feature.name);
  const [fGroup, setFGroup] = useState(r.capability ?? '');
  const [fKind, setFKind] = useState(r.feature_kind);

  const reset = () => {
    setMode(undefined); setComment(''); setText(''); setAskedOf(''); setDue(''); setRef(''); setAnswer(''); setSource(''); setError(undefined);
  };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try { await action(); reset(); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const decide = (body: RequirementDecisionBody) => run(() => api.decideRequirement(r.id, { ...body, comment: comment.trim() || undefined }));

  const open = r.questions.filter((q) => q.status === 'OPEN');
  const closed = r.questions.filter((q) => q.status !== 'OPEN');
  const outOfScope = r.scope === 'OUT_OF_SCOPE';
  const why = expert.why;
  const ask = (label: string, kind: 'owner' | 'sunset' | 'scope' | 'assess' | 'edit', locked = !expert.allowed) => (
    <button className="btn ghost small" disabled={locked} title={locked ? why : undefined}
            onClick={() => { if (kind === 'edit') { setFName(r.feature.name); setFGroup(r.capability ?? ''); setFKind(r.feature_kind); } setMode({ kind }); }}>{label}</button>
  );

  const form = () => {
    if (!mode) return null;
    const needComment = (mode.kind === 'scope' && !outOfScope) || (mode.kind === 'sunset' && sunset !== 'UNKNOWN') || mode.kind === 'drop'
      || mode.kind === 'assess';
    const submit = {
      edit: () => run(() => api.editFeature(r.feature.id, {
        ...(r.feature_manual && fName.trim() !== r.feature.name ? { name: fName.trim() } : {}),
        ...(r.feature_manual && fGroup.trim() !== (r.capability ?? '') ? { business_capability: fGroup.trim() } : {}),
        ...(fKind !== r.feature_kind ? { kind: fKind } : {}),
      })),
      assess: () => run(() => api.recordAssessment(r.id, { outcome, rationale: comment.trim() })),
      owner: () => decide({ decision: 'SET_OWNER', owner_team: team.trim(), owner_certainty: certainty }),
      sunset: () => decide({ decision: 'SET_SUNSET_BLOCKER', sunset_blocker: sunset }),
      scope: () => decide({ decision: outOfScope ? 'MARK_IN_SCOPE' : 'MARK_OUT_OF_SCOPE' }),
      ask: () => run(() => api.askQuestion(r.id, { text: text.trim(), asked_of: askedOf.trim(), weight, due: due || undefined, external_ref: ref.trim() || undefined })),
      answer: () => run(() => api.answerQuestion((mode as { id: string }).id, { answer: answer.trim(), source: source.trim() })),
      drop: () => run(() => api.dropQuestion((mode as { id: string }).id, comment.trim())),
    }[mode.kind];
    const changedAny = fKind !== r.feature_kind || (r.feature_manual && (fName.trim() !== r.feature.name || fGroup.trim() !== (r.capability ?? '')));
    const ready = !busy && (mode.kind !== 'edit' || (!!fName.trim() && changedAny)) && (mode.kind !== 'owner' || !!team.trim()) && (mode.kind !== 'ask' || (!!text.trim() && !!askedOf.trim()))
      && (mode.kind !== 'answer' || (!!answer.trim() && !!source.trim())) && (!needComment || !!comment.trim());
    const title = mode.kind === 'edit' ? 'Correct the feature' : mode.kind === 'assess' ? 'Record an assessment' : mode.kind === 'ask' ? 'Ask a question' : mode.kind === 'answer' ? 'Answer the question' : mode.kind === 'drop' ? 'Drop the question'
      : REQUIREMENT_DECISION_LABEL[mode.kind === 'owner' ? 'SET_OWNER' : mode.kind === 'sunset' ? 'SET_SUNSET_BLOCKER' : outOfScope ? 'MARK_IN_SCOPE' : 'MARK_OUT_OF_SCOPE'];
    return (
      <div className="req-form">
        <strong>{title}</strong>
        {mode.kind === 'owner' && (
          <>
            <label className="field"><span>Team that owns it</span><input value={team} onChange={(e) => setTeam(e.target.value)} /></label>
            <label className="field"><span>How sure are you?</span>
              <select value={certainty} onChange={(e) => setCertainty(e.target.value as 'CONFIRMED' | 'PROBABLE')}>
                <option value="CONFIRMED">Confirmed</option><option value="PROBABLE">Probable: a guess, or marked with a question mark</option>
              </select>
            </label>
          </>
        )}
        {mode.kind === 'edit' && (
          <>
            {!r.feature_manual && <p className="small muted">Found in the code: its name and group are written again by every analysis, so only its kind can be corrected here.</p>}
            <label className="field"><span>Name</span><input value={fName} disabled={!r.feature_manual} onChange={(e) => setFName(e.target.value)} /></label>
            <label className="field"><span>Group (area); empty for none</span><input value={fGroup} disabled={!r.feature_manual} onChange={(e) => setFGroup(e.target.value)} /></label>
            <label className="field"><span>Kind</span>
              <select value={fKind} onChange={(e) => setFKind(e.target.value as typeof fKind)}>
                <option value="VIEW">View</option><option value="PROCESS">Process</option><option value="OTHER">Other</option>
              </select>
            </label>
          </>
        )}
        {mode.kind === 'assess' && (
          <>
            <p className="small muted">For what no analysis can read. The newest assessment counts; the earlier ones stay in the history. A requirement still has to be approved.</p>
            <label className="field"><span>How far does the target meet it?</span>
              <select value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome)}>
                {OUTCOMES.map((o) => <option key={o} value={o}>{stateOf('outcome', o).label}</option>)}
              </select>
            </label>
          </>
        )}
        {mode.kind === 'sunset' && (
          <label className="field"><span>Does it stop the source application from being switched off?</span>
            <select value={sunset} onChange={(e) => setSunset(e.target.value as SunsetBlocker)}>
              {SUNSET_CHOICES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        )}
        {mode.kind === 'ask' && (
          <>
            <label className="field"><span>The question (required)</span><textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} /></label>
            <label className="field"><span>Put to (a person or a team, required)</span><input value={askedOf} onChange={(e) => setAskedOf(e.target.value)} /></label>
            <label className="field"><span>Does it hold the feature back?</span>
              <select value={weight} onChange={(e) => setWeight(e.target.value as QuestionWeight)}>
                <option value="BLOCKING">Yes: it needs this answer</option><option value="LATER">No: it can be answered later</option>
              </select>
            </label>
            <label className="field"><span>Answer wanted by (optional)</span><input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
            <label className="field"><span>Jira key or link (optional)</span><input value={ref} onChange={(e) => setRef(e.target.value)} /></label>
          </>
        )}
        {mode.kind === 'answer' && (
          <>
            <label className="field"><span>The answer (required)</span><textarea rows={2} value={answer} onChange={(e) => setAnswer(e.target.value)} /></label>
            <label className="field"><span>Where it comes from: a person, a page, a meeting (required)</span><input value={source} onChange={(e) => setSource(e.target.value)} /></label>
          </>
        )}
        {mode.kind !== 'ask' && mode.kind !== 'answer' && mode.kind !== 'edit' && (
          <label className="field">
            <span>{mode.kind === 'drop' ? 'Why it is no longer needed (required)' : mode.kind === 'assess' ? 'The reasons it rests on (required)'
              : needComment ? 'What it rests on (required)' : 'Comment (optional)'}</span>
            <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} />
          </label>
        )}
        <div className="row-wrap">
          <button className="btn ghost small" onClick={reset}>Cancel</button>
          <button className="btn primary small" disabled={!ready} onClick={submit}>Save</button>
        </div>
      </div>
    );
  };

  const questionRow = (q: Question) => (
    <li key={q.id}>
      <div className="row-wrap">
        <Pill kind="question" value={q.status} />
        <Tag tone={q.weight === 'BLOCKING' ? 'wa' : undefined} title={q.weight === 'BLOCKING' ? 'Holds the feature back until it is answered' : 'Does not hold the feature back'}>
          {q.weight === 'BLOCKING' ? 'Holds it back' : 'Can wait'}
        </Tag>
        <strong>{q.asked_of}</strong>
        {q.variant_id && <Tag title="Holds back only this variant">{r.variants.find((v) => v.id === q.variant_id)?.name ?? 'A removed variant'}</Tag>}
        {q.due && <span className="muted">by {fmtDay(q.due.slice(0, 10))}</span>}
        {q.external_ref && <Tag mono>{q.external_ref}</Tag>}
      </div>
      <div>{q.text}</div>
      {q.answer && <div className="muted">Answer: {q.answer} <span>({q.answer_source}, {q.answered_by}, {fmtDate(q.answered_at)})</span></div>}
      {q.drop_reason && <div className="muted">Dropped: {q.drop_reason}</div>}
      {q.status === 'OPEN' && !mode && (
        <div className="row-wrap">
          <button className="btn ghost small" onClick={() => setMode({ kind: 'answer', id: q.id })}>Answer</button>
          <button className="btn ghost small" disabled={!expert.allowed} title={why} onClick={() => setMode({ kind: 'drop', id: q.id })}>Drop</button>
        </div>
      )}
    </li>
  );

  return (
    <section className="req-body" aria-label="Exit of this feature">
      <div className="row-wrap">
        <Pill kind="featureVerdict" value={r.verdict} />
        <Pill kind="sunsetBlocker" value={r.sunset_blocker} />
        <Pill kind="ownerCertainty" value={r.owner_certainty} />
      </div>
      <p>{r.verdict_reason}</p>
      <ul className="small">
        <li>Owner: {r.owner_team ?? 'nobody named yet'}{r.owner_source && <span className="muted"> &mdash; {OWNER_SOURCE[r.owner_source] ?? r.owner_source}</span>}</li>
        <li>Sunset blocker: {stateOf('sunsetBlocker', r.sunset_blocker).label.toLowerCase()}{r.sunset_blocker_reason && <> &mdash; {r.sunset_blocker_reason}</>}</li>
        <li>{outOfScope ? <>Left out of scope: {r.scope_reason}</> : 'In scope'}</li>
      </ul>
      {r.inventory && (
        <div>
          <span className="small muted">From the inventory table, row {r.inventory.row} (as written, not checked)</span>
          <ul className="small">
            {r.inventory.priority && <li>Priority: {r.inventory.priority}</li>}
            {r.inventory.dependencies && <li>Depends on: {r.inventory.dependencies}</li>}
            {r.inventory.notes && <li>Notes: {r.inventory.notes}</li>}
            {Object.entries(r.inventory.other ?? {}).map(([k, v]) => <li key={k}>{k}: {v}</li>)}
          </ul>
        </div>
      )}
      <Variants r={r} onDone={onDone} />
      <Prerequisites r={r} onDone={onDone} />
      <FeatureUsers r={r} onDone={onDone} />
      <FeatureUsage r={r} onDone={onDone} />
      {!mode && (
        <div className="row-wrap">
          {ask(r.owner_team ? 'Change owner' : 'Set owner', 'owner')}
          {ask('Answer sunset blocker', 'sunset')}
          {ask(outOfScope ? 'Bring back into scope' : 'Leave out of scope', 'scope')}
          {ask('Record an assessment', 'assess')}
          {ask('Correct the feature', 'edit')}
          <button className="btn ghost small" onClick={() => setMode({ kind: 'ask' })}>Ask a question</button>
        </div>
      )}
      <ErrorNote error={error} />
      {form()}
      {r.questions.length > 0 && (
        <div>
          <span className="small muted">Questions ({open.length} open)</span>
          <ul className="small">{[...open, ...closed].map(questionRow)}</ul>
        </div>
      )}
    </section>
  );
}
