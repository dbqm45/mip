import { useState } from 'react';
import { api, Certainty, Prerequisite, RequirementDetail } from '../api';
import { useAsync, useExpertRole } from '../hooks';
import { stateOf } from '../labels';
import { ErrorNote, Pill, Tag } from './ui';

/**
 * What the feature waits for that a person declared: another requirement of the project, or work somewhere else (another team's,
 * another system's). Open and stated or assumed, it holds the feature back; an unverified lead is shown and holds nothing.
 * A requirement it waits for ends it by being accepted; other work is marked done by a person.
 */

type Mode = { kind: 'add' } | { kind: 'done' | 'drop'; id: string } | undefined;

export function Prerequisites({ r, onDone }: { r: RequirementDetail; onDone: () => void }) {
  const expert = useExpertRole();
  const [mode, setMode] = useState<Mode>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [title, setTitle] = useState('');
  const [kind, setKind] = useState<Prerequisite['kind']>('EXTERNAL');
  const [team, setTeam] = useState('');
  const [ref, setRef] = useState('');
  const [target, setTarget] = useState('');
  const [certainty, setCertainty] = useState<Certainty>('STATED');
  const [note, setNote] = useState('');
  const [text, setText] = useState('');

  // The requirements of the project it could wait for, read only when one is chosen as the kind.
  const others = useAsync(() => (mode?.kind === 'add' && kind === 'INTERNAL' ? api.exitPlan(r.project_id) : Promise.resolve(undefined)),
                          [mode?.kind, kind, r.project_id]);
  const choices = (others.data?.items ?? []).filter((i) => i.requirement_id !== r.id);

  const reset = () => {
    setMode(undefined); setTitle(''); setTeam(''); setRef(''); setTarget(''); setNote(''); setText(''); setCertainty('STATED'); setKind('EXTERNAL'); setError(undefined);
  };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try { await action(); reset(); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const holding = r.prerequisites.filter((p) => p.holds).length;

  const form = () => {
    if (!mode) return null;
    if (mode.kind === 'add') {
      const ready = !busy && !!title.trim() && (kind === 'INTERNAL' ? !!target : !!(team.trim() || ref.trim()));
      return (
        <div className="req-form">
          <strong>Add a prerequisite</strong>
          <label className="field"><span>What it waits for (required)</span><input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
          <label className="field"><span>It is</span>
            <select value={kind} onChange={(e) => setKind(e.target.value as Prerequisite['kind'])}>
              <option value="EXTERNAL">Work somewhere else: another team, another system</option>
              <option value="INTERNAL">Another requirement of this project</option>
            </select>
          </label>
          {kind === 'EXTERNAL' ? (
            <>
              <label className="field"><span>Whose work it is (a team)</span><input value={team} onChange={(e) => setTeam(e.target.value)} /></label>
              <label className="field"><span>Jira key or link (needed if no team)</span><input value={ref} onChange={(e) => setRef(e.target.value)} /></label>
            </>
          ) : (
            <label className="field"><span>The requirement it waits for</span>
              <select value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">choose</option>
                {choices.map((i) => <option key={i.requirement_id} value={i.requirement_id}>{i.feature}</option>)}
              </select>
            </label>
          )}
          <label className="field"><span>How sure are you?</span>
            <select value={certainty} onChange={(e) => setCertainty(e.target.value as Certainty)}>
              {(['STATED', 'ASSUMED', 'UNVERIFIED'] as Certainty[]).map((c) => <option key={c} value={c}>{stateOf('certainty', c).label}: {stateOf('certainty', c).hint}</option>)}
            </select>
          </label>
          <label className="field"><span>Where it comes from (optional)</span><input value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <div className="row-wrap">
            <button className="btn ghost small" onClick={reset}>Cancel</button>
            <button className="btn primary small" disabled={!ready}
                    onClick={() => void run(() => api.addPrerequisite(r.id, {
                      title: title.trim(), kind, certainty, source_note: note.trim() || undefined,
                      ...(kind === 'INTERNAL' ? { target_requirement_id: target } : { team: team.trim() || undefined, external_ref: ref.trim() || undefined }),
                    }))}>Save</button>
          </div>
        </div>
      );
    }
    const done = mode.kind === 'done';
    return (
      <div className="req-form">
        <strong>{done ? 'Mark the work as done' : 'Drop the prerequisite'}</strong>
        <label className="field"><span>{done ? 'What was done, and where it can be seen (required)' : 'Why it is not a prerequisite (required)'}</span>
          <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <div className="row-wrap">
          <button className="btn ghost small" onClick={reset}>Cancel</button>
          <button className="btn primary small" disabled={busy || !text.trim()}
                  onClick={() => void run(() => (done ? api.finishPrerequisite(mode.id, text.trim()) : api.dropPrerequisite(mode.id, text.trim())))}>Save</button>
        </div>
      </div>
    );
  };

  return (
    <div role="group" aria-label="Prerequisites of this feature">
      <span className="small muted">Waits for ({r.prerequisites.length}{holding > 0 ? `, ${holding} hold it back` : ''})</span>
      {r.prerequisites.length > 0 && (
        <ul className="small">
          {r.prerequisites.map((p) => (
            <li key={p.id}>
              <div className="row-wrap">
                <Pill kind="prerequisite" value={p.status} />
                <Pill kind="certainty" value={p.certainty} />
                <strong>{p.who}</strong>
                {p.kind === 'INTERNAL' && <Tag title="Another requirement of this project">{p.target_feature}</Tag>}
                {p.external_ref && <Tag mono>{p.external_ref}</Tag>}
              </div>
              <div>{p.title}</div>
              {p.holds && <div className="muted">Holds the feature back.</div>}
              {p.source_note && <div className="muted">{p.source_note}</div>}
              {p.closing_note && <div className="muted">{p.status === 'DONE' ? 'Done' : 'Dropped'}: {p.closing_note}</div>}
              {p.status === 'OPEN' && !mode && (
                <div className="row-wrap">
                  {p.kind === 'EXTERNAL' && (
                    <button className="btn ghost small" disabled={!expert.allowed} title={expert.why} onClick={() => setMode({ kind: 'done', id: p.id })}>Mark done</button>
                  )}
                  <button className="btn ghost small" disabled={!expert.allowed} title={expert.why} onClick={() => setMode({ kind: 'drop', id: p.id })}>Drop</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!mode && <button className="btn ghost small" onClick={() => setMode({ kind: 'add' })}>Add a prerequisite</button>}
      <ErrorNote error={error} />
      {form()}
    </div>
  );
}
