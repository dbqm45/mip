import { useState } from 'react';
import { api, Certainty, RequirementDetail } from '../api';
import { fmtDate, stateOf } from '../labels';
import { ErrorNote, Pill } from './ui';

/**
 * How much the feature is still used: "0 actions in the last 90 days", typed in by whoever found it out, with where it comes from
 * and how sure they are. Nothing here measures it. Every record stays (the newest is the answer); it informs the people who decide,
 * and it changes no verdict.
 */
export function FeatureUsage({ r, onDone }: { r: RequirementDetail; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [actions, setActions] = useState('0');
  const [days, setDays] = useState('90');
  const [lastSeen, setLastSeen] = useState('');
  const [certainty, setCertainty] = useState<Certainty>('STATED');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();

  const reset = () => { setOpen(false); setActions('0'); setDays('90'); setLastSeen(''); setCertainty('STATED'); setNote(''); setError(undefined); };
  const save = async () => {
    setBusy(true);
    try {
      await api.recordUsage(r.id, { actions: Number(actions), window_days: Number(days), last_seen: lastSeen || undefined, certainty, source_note: note.trim() || undefined });
      reset();
      onDone();
    } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const valid = Number.isInteger(Number(actions)) && Number(actions) >= 0 && Number.isInteger(Number(days)) && Number(days) >= 1;
  const [latest, ...earlier] = r.usage;

  return (
    <div role="group" aria-label="Usage of this feature">
      <span className="small muted">How much it is still used</span>
      {latest ? (
        <div className="small">
          <div className="row-wrap"><strong>{latest.said}</strong><Pill kind="certainty" value={latest.certainty} /></div>
          <div className="muted">{latest.created_by ?? 'somebody'}, {fmtDate(latest.created_at)}{latest.source_note ? `: ${latest.source_note}` : ''}</div>
          {earlier.length > 0 && <div className="muted">Before: {earlier.map((u) => u.said).join('; ')}</div>}
        </div>
      ) : <p className="small muted">Nobody has said yet.</p>}
      {!open && <button className="btn ghost small" onClick={() => setOpen(true)}>{latest ? 'Say it again' : 'Say how much it is used'}</button>}
      <ErrorNote error={error} />
      {open && (
        <div className="req-form">
          <strong>Usage of the feature</strong>
          <label className="field"><span>How many times it was used</span><input inputMode="numeric" value={actions} onChange={(e) => setActions(e.target.value)} /></label>
          <label className="field"><span>In the last how many days</span><input inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} /></label>
          <label className="field"><span>Last used on (optional)</span><input type="date" value={lastSeen} onChange={(e) => setLastSeen(e.target.value)} /></label>
          <label className="field"><span>How sure are you?</span>
            <select value={certainty} onChange={(e) => setCertainty(e.target.value as Certainty)}>
              {(['STATED', 'ASSUMED', 'UNVERIFIED'] as Certainty[]).map((c) => <option key={c} value={c}>{stateOf('certainty', c).label}: {stateOf('certainty', c).hint}</option>)}
            </select>
          </label>
          <label className="field"><span>Where it comes from (optional)</span><input value={note} onChange={(e) => setNote(e.target.value)} placeholder="for example: the access log of the gateway" /></label>
          <div className="row-wrap">
            <button className="btn ghost small" onClick={reset}>Cancel</button>
            <button className="btn primary small" disabled={busy || !valid} onClick={() => void save()}>Save</button>
          </div>
        </div>
      )}
    </div>
  );
}
