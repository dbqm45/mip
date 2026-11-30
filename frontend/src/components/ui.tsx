import { ReactNode, useEffect, useRef } from 'react';
import { Icon, IconName } from './icons';
import type { Coverage, Evidence } from '../api';
import {
  COVERAGE_LABEL, DIMENSIONS, DIMENSION_LABEL, STATUS_HINT, STATUS_LABEL, STATUS_ORDER, shortSha,
} from '../labels';

const STATUS_ICON: Record<string, IconName> = {
  FUNCTIONALLY_VERIFIED: 'checkDouble',
  IMPLEMENTED: 'check',
  PARTIALLY_MIGRATED: 'progress',
  REQUIRES_REVIEW: 'wait',
  NOT_STARTED: 'cross',
  DIFFERENT_BY_DESIGN: 'dash',
  IDENTIFIED: 'dash',
};

const RUN_TONE: Record<string, [string, IconName]> = {
  COMPLETED: ['is-ok', 'check'], PASSED: ['is-ok', 'check'],
  RUNNING: ['is-pr', 'progress'], QUEUED: ['is-pr', 'wait'],
  FAILED: ['is-bad', 'cross'], ERROR: ['is-wa', 'alert'],
};

/** Job / test-run state as a pill (icon + word). */
export function RunPill({ status, label }: { status: string; label: string }) {
  const [tone, icon] = RUN_TONE[status] ?? ['is-neu', 'dash'];
  return <span className={`pill ${tone}`}><Icon name={icon} size={14} stroke={2.4} className={status === 'RUNNING' ? 'spin' : undefined} />{label}</span>;
}

/** State pill: always icon + word (Soft). */
export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`pill st-${status}`} title={STATUS_HINT[status]}>
      <Icon name={STATUS_ICON[status] ?? 'dash'} size={14} stroke={2.4} />
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function Tag({ children, tone = 'neutral', title }: { children: ReactNode; tone?: string; title?: string }) {
  return <span className={`tag tone-${tone}`} title={title}>{children}</span>;
}

export function SideMark({ side }: { side: 'B' | 'A' }) {
  return <span className={`side side-${side}`} title={side === 'B' ? 'Aplikacja źródłowa (B)' : 'Aplikacja docelowa (A)'}>{side}</span>;
}

/** One cell per analysis dimension: the signature element of MIP. */
export function CoverageStrip({ coverage, compact }: { coverage: Record<string, Coverage | string>; compact?: boolean }) {
  return (
    <div className={`strip ${compact ? 'strip-compact' : ''}`} role="list" aria-label="Pokrycie wymiarów">
      {DIMENSIONS.map((d) => {
        const c = (coverage[d] ?? 'NOT_APPLICABLE') as string;
        return (
          <span key={d} role="listitem" className={`cell cv-${c}`} title={`${DIMENSION_LABEL[d]}: ${COVERAGE_LABEL[c]}`}>
            {!compact && <span className="cell-label">{DIMENSION_LABEL[d]}</span>}
          </span>
        );
      })}
    </div>
  );
}

export function CoverageLegend() {
  return (
    <div className="legend">
      {(['FULL', 'PARTIAL', 'NONE', 'NOT_APPLICABLE'] as const).map((c) => (
        <span key={c}><span className={`cell cv-${c} legend-swatch`} />{COVERAGE_LABEL[c]}</span>
      ))}
    </div>
  );
}

export function StatusBar({ dist, total }: { dist: Record<string, number>; total?: number }) {
  const sum = total ?? Object.values(dist).reduce((a, b) => a + b, 0);
  if (!sum) return <div className="statusbar empty" />;
  return (
    <div className="statusbar" role="img" aria-label="Rozkład statusów">
      {STATUS_ORDER.filter((s) => dist[s]).map((s) => (
        <span key={s} className={`seg st-${s}`} style={{ flexGrow: dist[s] }} title={`${STATUS_LABEL[s]}: ${dist[s]}`} />
      ))}
    </div>
  );
}

export function Confidence({ value }: { value: number }) {
  const v = Math.round(value * 100);
  const tone = v >= 85 ? 'good' : v >= 70 ? 'mid' : 'low';
  return (
    <span className={`conf conf-${tone}`} title="Pewność analizy">
      <span className="conf-bar"><span style={{ width: `${v}%` }} /></span>
      {v}%
    </span>
  );
}

export function EvidenceList({ items }: { items: Partial<Evidence>[] }) {
  if (!items.length) return <p className="muted">Brak dowodów — ustalenie nie może zostać uznane za fakt.</p>;
  return (
    <ul className="evidence">
      {items.map((e, i) => (
        <li key={e.id ?? i}>
          <Tag tone="ev">{e.kind}</Tag>
          <div>
            <code className="path">{e.repository ? `${e.repository}/` : ''}{e.path}{e.line_start ? `:${e.line_start}` : ''}</code>
            <div className="ev-meta">
              {e.symbol && <span>{e.symbol}</span>}
              {e.excerpt && <span className="mono">{e.excerpt}</span>}
              {e.commit_sha && <span title={e.commit_sha}>commit <code>{shortSha(e.commit_sha)}</code></span>}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function Drawer({ open, onClose, title, children, wide }: {
  open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    ref.current?.focus();
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="drawer-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className={`drawer ${wide ? 'drawer-wide' : ''}`} role="dialog" aria-modal="true" tabIndex={-1} ref={ref}>
        <header className="drawer-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Zamknij"><Icon name="close" /></button>
        </header>
        <div className="drawer-body">{children}</div>
      </aside>
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function ErrorNote({ error }: { error?: Error }) {
  if (!error) return null;
  return <div className="note error" role="alert">{error.message}</div>;
}

export function Loading() {
  return <div className="loading" aria-live="polite"><Icon name="progress" size={16} stroke={2.4} className="spin" /> Wczytywanie…</div>;
}

export function Pager({ page, total, limit, onPage }: { page: number; total: number; limit: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / limit));
  if (pages <= 1) return null;
  return (
    <div className="pager">
      <button className="btn ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>Poprzednia</button>
      <span>Strona {page} z {pages}</span>
      <button className="btn ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>Następna</button>
    </div>
  );
}

export function Select({ value, onChange, options, label }: {
  value: string; onChange: (v: string) => void; options: [string, string][]; label: string;
}) {
  return (
    <label className="field inline">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}
