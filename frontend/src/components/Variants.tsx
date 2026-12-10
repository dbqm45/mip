import { useState } from 'react';
import { api, QuestionWeight, RequirementDetail } from '../api';
import { useExpertRole } from '../hooks';
import { stateOf } from '../labels';
import { ErrorNote, Pill } from './ui';

/**
 * The variants of one feature (Transit, Home, Workplace): the same view or process, answered on its own in each. The feature
 * can move only where every variant can, so its verdict is the worst of theirs; what is asked about one variant holds back
 * only that variant.
 */

type Outcome = 'EQUIVALENT' | 'EQUIVALENT_WITH_APPROVED_DEVIATIONS' | 'PARTIAL' | 'NOT_EQUIVALENT';
const OUTCOMES: Outcome[] = ['EQUIVALENT', 'EQUIVALENT_WITH_APPROVED_DEVIATIONS', 'PARTIAL', 'NOT_EQUIVALENT'];

type Mode = { kind: 'add' } | { kind: 'judge' | 'ask' | 'remove'; id: string } | undefined;

export function Variants({ r, onDone }: { r: RequirementDetail; onDone: () => void }) {
  const expert = useExpertRole();
  const [mode, setMode] = useState<Mode>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [name, setName] = useState('');
  const [outcome, setOutcome] = useState<Outcome | ''>('EQUIVALENT');
  const [reasons, setReasons] = useState('');
  const [text, setText] = useState('');
  const [askedOf, setAskedOf] = useState('');
  const [weight, setWeight] = useState<QuestionWeight>('BLOCKING');

  const reset = () => { setMode(undefined); setName(''); setReasons(''); setText(''); setAskedOf(''); setError(undefined); };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try { await action(); reset(); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const current = mode && mode.kind !== 'add' ? r.variants.find((v) => v.id === mode.id) : undefined;

  const form = () => {
    if (!mode) return null;
    const ready = !busy && (mode.kind !== 'add' || !!name.trim()) && (mode.kind !== 'judge' || outcome === '' || !!reasons.trim())
      && (mode.kind !== 'ask' || (!!text.trim() && !!askedOf.trim()));
    const submit = () => {
      if (mode.kind === 'add') return run(() => api.addVariant(r.id, name.trim()));
      if (mode.kind === 'judge') return run(() => api.judgeVariant(mode.id, outcome === '' ? { outcome: null } : { outcome, rationale: reasons.trim() }));
      if (mode.kind === 'ask') return run(() => api.askQuestion(r.id, { text: text.trim(), asked_of: askedOf.trim(), weight, variant_id: mode.id }));
      return run(() => api.removeVariant(mode.id));
    };
    return (
      <div className="req-form">
        <strong>
          {mode.kind === 'add' ? 'Add a variant' : mode.kind === 'judge' ? `Judge ${current?.name}` : mode.kind === 'ask' ? `Ask about ${current?.name}` : `Remove ${current?.name}`}
        </strong>
        {mode.kind === 'add' && (
          <label className="field"><span>Name, for example Transit, Home or Workplace</span><input value={name} onChange={(e) => setName(e.target.value)} /></label>
        )}
        {mode.kind === 'judge' && (
          <>
            <label className="field"><span>How far does the target meet it in this variant?</span>
              <select value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome | '')}>
                {OUTCOMES.map((o) => <option key={o} value={o}>{stateOf('outcome', o).label}</option>)}
                <option value="">Take the judgement back: not known again</option>
              </select>
            </label>
            {outcome !== '' && (
              <label className="field"><span>The reasons it rests on (required)</span><textarea rows={2} value={reasons} onChange={(e) => setReasons(e.target.value)} /></label>
            )}
          </>
        )}
        {mode.kind === 'ask' && (
          <>
            <label className="field"><span>The question (required)</span><textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} /></label>
            <label className="field"><span>Put to (a person or a team, required)</span><input value={askedOf} onChange={(e) => setAskedOf(e.target.value)} /></label>
            <label className="field"><span>Does it hold this variant back?</span>
              <select value={weight} onChange={(e) => setWeight(e.target.value as QuestionWeight)}>
                <option value="BLOCKING">Yes: it needs this answer</option><option value="LATER">No: it can be answered later</option>
              </select>
            </label>
          </>
        )}
        {mode.kind === 'remove' && <p className="small">Open questions about this variant are dropped with it. It stays in the history.</p>}
        <div className="row-wrap">
          <button className="btn ghost small" onClick={reset}>Cancel</button>
          <button className="btn primary small" disabled={!ready} onClick={submit}>{mode.kind === 'remove' ? 'Remove' : 'Save'}</button>
        </div>
      </div>
    );
  };

  const locked = !expert.allowed;
  return (
    <div aria-label="Variants of this feature" role="group">
      <span className="small muted">
        Variants ({r.variants.length}){r.variants.length > 0 ? ': it can move only where every variant can' : ''}
      </span>
      {r.variants.length > 0 && (
        <ul className="small">
          {r.variants.map((v) => (
            <li key={v.id}>
              <div className="row-wrap"><Pill kind="featureVerdict" value={v.verdict} /><strong>{v.name}</strong></div>
              <div>{v.verdict_reason}</div>
              {!mode && (
                <div className="row-wrap">
                  <button className="btn ghost small" disabled={locked} title={expert.why} onClick={() => { setOutcome(v.outcome === 'UNDETERMINED' ? 'EQUIVALENT' : (v.outcome as Outcome | null) ?? 'EQUIVALENT'); setMode({ kind: 'judge', id: v.id }); }}>Judge</button>
                  <button className="btn ghost small" onClick={() => setMode({ kind: 'ask', id: v.id })}>Ask</button>
                  <button className="btn ghost small" disabled={locked} title={expert.why} onClick={() => setMode({ kind: 'remove', id: v.id })}>Remove</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!mode && <button className="btn ghost small" disabled={locked} title={expert.why} onClick={() => setMode({ kind: 'add' })}>Add a variant</button>}
      <ErrorNote error={error} />
      {form()}
    </div>
  );
}
