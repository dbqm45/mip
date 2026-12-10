import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, Me } from './api';

export interface Async<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
  reload: () => void;
}

/** Load data from an async function; runs again when deps change. Optional polling interval (ms). */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[], pollMs?: number | false): Async<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<Error>();
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  useEffect(() => {
    let alive = true;
    setLoading(true);
    fnRef.current()
      .then((d) => { if (alive) { setData(d); setError(undefined); } })
      .catch((e) => { if (alive) setError(e); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  useEffect(() => {
    if (!pollMs) return;
    const t = setInterval(() => setTick((x) => x + 1), pollMs);
    return () => clearInterval(t);
  }, [pollMs]);

  const reload = useCallback(() => setTick((x) => x + 1), []);
  return { data, error, loading, reload };
}

let meOnce: Promise<Me> | undefined;

/** May this person make the decisions that need the role of a domain expert? The server decides in the end; this only
 * stops the interface from offering what would be refused. While it is not known yet, the answer is yes. */
/**
 * Filters kept in the URL, so a filtered list can be linked to and survives a reload. `get` falls back to `defaults`;
 * setting a filter back to its default drops it from the URL. `onChange` runs on every filter change (to go back to
 * page 1), but not when only the open item (`open`) changes: that is not a filter.
 */
export function useUrlFilters(defaults: Record<string, string> = {}, onChange?: () => void) {
  const [params, setParams] = useSearchParams();
  const get = (k: string) => params.get(k) ?? defaults[k] ?? '';
  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v === null || v === (defaults[k] ?? '')) next.delete(k); else next.set(k, v);
    setParams(next, { replace: true });
    if (k !== 'open') onChange?.();
  };
  return { params, get, set };
}

/**
 * Keys that do something on a page (j and k to move, a and r to decide). Only while `enabled`, never while somebody is typing in a
 * field, and never with a modifier held (so the shortcuts of the browser keep working).
 */
export function useShortcuts(keys: Record<string, () => void>, enabled = true) {
  const latest = useRef(keys);
  latest.current = keys;
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || t.isContentEditable)) return;
      const action = latest.current[e.key.toLowerCase()];
      if (action) { e.preventDefault(); action(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [enabled]);
}

export function useExpertRole():{ allowed: boolean; why: string | undefined } {
  const [me, setMe] = useState<Me>();
  useEffect(() => {
    meOnce ??= api.me();
    let alive = true;
    meOnce.then((m) => { if (alive) setMe(m); }).catch(() => { meOnce = undefined; });
    return () => { alive = false; };
  }, []);
  const allowed = !me || me.auth === 'none' || me.roles.includes('domain_expert');
  return { allowed, why: allowed ? undefined : 'Needs the role of a domain expert, which you do not have' };
}