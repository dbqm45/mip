import { useState } from 'react';
import { Access, api, Certainty, RequirementDetail } from '../api';
import { useExpertRole } from '../hooks';
import { stateOf } from '../labels';
import { ErrorNote, Pill } from './ui';

/**
 * Who uses the feature, and what they may do there: "Control Tower, read and write". Said by whoever knows, with how sure
 * they are. It tells the people who decide who is affected; it decides nothing.
 */

const ACCESS_LABEL: Record<Access, string> = { READ: 'can read', WRITE: 'can read and write' };

export function FeatureUsers({ r, onDone }: { r: RequirementDetail; onDone: () => void }) {
  const expert = useExpertRole();
  const [open, setOpen] = useState(false);
  const [group, setGroup] = useState('');
  const [access, setAccess] = useState<Access>('READ');
  const [certainty, setCertainty] = useState<Certainty>('STATED');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();

  const reset = () => { setOpen(false); setGroup(''); setAccess('READ'); setCertainty('STATED'); setNote(''); setError(undefined); };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try { await action(); reset(); onDone(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const change = (u: RequirementDetail['users'][number]) => {
    setGroup(u.user_group); setAccess(u.access); setCertainty(u.certainty); setNote(u.source_note ?? ''); setOpen(true);
  };

  return (
    <div role="group" aria-label="Users of this feature">
      <span className="small muted">Who uses it ({r.users.length})</span>
      {r.users.length > 0 && (
        <ul className="small">
          {r.users.map((u) => (
            <li key={u.id}>
              <div className="row-wrap">
                <strong>{u.user_group}</strong> {ACCESS_LABEL[u.access]}
                <Pill kind="certainty" value={u.certainty} />
              </div>
              {u.source_note && <div className="muted">{u.source_note}</div>}
              {!open && (
                <div className="row-wrap">
                  <button className="btn ghost small" onClick={() => change(u)}>Change</button>
                  <button className="btn ghost small" disabled={!expert.allowed} title={expert.why} onClick={() => void run(() => api.removeUser(u.id))}>Remove</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!open && <button className="btn ghost small" onClick={() => setOpen(true)}>Add a group of users</button>}
      <ErrorNote error={error} />
      {open && (
        <div className="req-form">
          <strong>Users of the feature</strong>
          <label className="field"><span>Who they are: a team, a role, a department (required)</span><input value={group} onChange={(e) => setGroup(e.target.value)} /></label>
          <label className="field"><span>What they may do</span>
            <select value={access} onChange={(e) => setAccess(e.target.value as Access)}>
              <option value="READ">Read</option><option value="WRITE">Read and write</option>
            </select>
          </label>
          <label className="field"><span>How sure are you?</span>
            <select value={certainty} onChange={(e) => setCertainty(e.target.value as Certainty)}>
              {(['STATED', 'ASSUMED', 'UNVERIFIED'] as Certainty[]).map((c) => <option key={c} value={c}>{stateOf('certainty', c).label}: {stateOf('certainty', c).hint}</option>)}
            </select>
          </label>
          <label className="field"><span>Where it comes from (optional)</span><input value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <div className="row-wrap">
            <button className="btn ghost small" onClick={reset}>Cancel</button>
            <button className="btn primary small" disabled={busy || !group.trim()}
                    onClick={() => void run(() => api.putUser(r.id, { user_group: group.trim(), access, certainty, source_note: note.trim() || undefined }))}>Save</button>
          </div>
        </div>
      )}
    </div>
  );
}
