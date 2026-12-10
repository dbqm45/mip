import { createContext, CSSProperties, ReactNode, useContext, useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { Icon, IconName } from './icons';
import type { Coverage, Evidence } from '../api';
import {
  COVERAGE_LABEL, DIMENSIONS, DIMENSION_LABEL, fmtDate, STATUS_LABEL, STATUS_ORDER, shortSha, stateOf, StateKind, Tone,
} from '../labels';

/**
 * A state, always as icon + word, in the tone the registry (`STATES` in labels.ts) gives it. `label` replaces the word
 * where the API sends its own; `title` the hint.
 */
export function Pill({ kind, value, label, title }: { kind: StateKind; value: string; label?: ReactNode; title?: string }) {
  const s = stateOf(kind, value);
  return (
    <span className={`pill tone-${s.tone}`} title={title ?? s.hint}>
      <Icon name={s.icon} size={14} stroke={2.4} className={s.spin ? 'spin' : undefined} />
      {label ?? s.label}
    </span>
  );
}

/** A label that is not a state (a category, a kind, a count): plain, or tinted with a tone. */
export function Tag({ children, tone, mono, title }: { children: ReactNode; tone?: Tone; mono?: boolean; title?: string }) {
  return <span className={`tag${tone ? ` tone-${tone}` : ''}${mono ? ' mono' : ''}`} title={title}>{children}</span>;
}

/**
 * A number and what it counts: the value on top, the label below. `of` adds "/ total", `tone` colours the number,
 * `to` makes the tile a link to the list it counts (filtered), `sub` adds a line of detail. `plain` drops the frame,
 * for a figure inside a row.
 */
export function StatCard({ value, of, label, sub, tone, to, title, plain }: {
  value?: ReactNode; of?: ReactNode; label: ReactNode; sub?: ReactNode; tone?: Tone; to?: string; title?: string; plain?: boolean;
}) {
  const className = `stat${plain ? ' plain' : ''}${tone ? ` tone-${tone}` : ''}`;
  const body = (
    <>
      {value != null && <span className="v">{value}{of != null && <small> / {of}</small>}</span>}
      <span className="l">{label}</span>
      {sub && <span className="sub">{sub}</span>}
    </>
  );
  return to
    ? <Link className={className} to={to} title={title}>{body}</Link>
    : <div className={className} title={title}>{body}</div>;
}

/**
 * The top of every page: an optional way back (or `eyebrow` above the title), the title, one sentence on what the page
 * is for, the analysis it rests on (`context`), and on the right what the page offers (`actions`: buttons or a legend).
 * `hero` is the large title of the start page.
 */
export function PageHeader({ title, subtitle, back, eyebrow, context, actions, hero }: {
  title: ReactNode; subtitle?: ReactNode; back?: { to: string; label: string }; eyebrow?: ReactNode;
  context?: ReactNode; actions?: ReactNode; hero?: boolean;
}) {
  return (
    <header className={`page-head${hero ? ' hero' : ''}`}>
      <div className="ph-main">
        {back && <Link to={back.to} className="back">{back.label}</Link>}
        {eyebrow}
        <h1>{title}</h1>
        {subtitle && <p className="ph-sub">{subtitle}</p>}
        {context && <div className="ph-context">{context}</div>}
      </div>
      {actions && <div className="ph-actions">{actions}</div>}
    </header>
  );
}

/** Which analysis a page reads from: when it finished and the commits of B and A it ran on. */
export function AnalysisContext({ analysis, prefix = 'Based on analysis' }: {
  analysis: { finished_at?: string | null; source_commits: (string | null)[]; target_commits: (string | null)[] }; prefix?: string;
}) {
  const commits = (side: string, list: (string | null)[]) => (
    <span title={list.join(', ')}>
      {side} <code>{shortSha(list[0])}</code>{list.length > 1 && <> +{list.length - 1}</>}
    </span>
  );
  return (
    <span className="analysis-context">
      {prefix} {fmtDate(analysis.finished_at)} · {commits('B', analysis.source_commits)} → {commits('A', analysis.target_commits)}
    </span>
  );
}

/** The two applications of a comparison, source to target, with the commits of the latest analysis when there is one. */
export function AppsContext({ source, target, analysis }: {
  source?: string; target?: string; analysis?: { source_commits: (string | null)[]; target_commits: (string | null)[] } | null;
}) {
  return (
    <span className="analysis-context">
      <SideMark side="B" /> {source ?? 'Source'}{analysis && <> <code>{shortSha(analysis.source_commits[0])}</code></>}
      {' '}&rarr;{' '}
      <SideMark side="A" /> {target ?? 'Target'}{analysis && <> <code>{shortSha(analysis.target_commits[0])}</code></>}
    </span>
  );
}

/** The words after a heading: a count of what it holds and a short hint, in the same order everywhere. */
function HeadingExtras({ count, hint }: { count?: ReactNode; hint?: ReactNode }) {
  return (
    <>
      {count != null && <span className="count">{count}</span>}
      {hint && <span className="hint">{hint}</span>}
    </>
  );
}

/** A part of a page under its own heading (no frame), with an optional count, hint and actions on the right. */
export function Section({ title, count, hint, actions, id, className, label, children }: {
  title: ReactNode; count?: ReactNode; hint?: ReactNode; actions?: ReactNode; id?: string; className?: string;
  label?: string; children: ReactNode;
}) {
  const auto = useId();
  const headingId = id ?? auto;
  return (
    <section className={`section${className ? ` ${className}` : ''}`} aria-labelledby={label ? undefined : headingId} aria-label={label}>
      <div className="section-head">
        <h2 className="section-h" id={headingId}>{title}<HeadingExtras count={count} hint={hint} /></h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

/** The heading row of a card: icon, title, count and hint on the left, actions (a link, a legend) on the right. */
export function CardTitle({ title, icon, count, hint, actions }: {
  title: ReactNode; icon?: IconName; count?: ReactNode; hint?: ReactNode; actions?: ReactNode;
}) {
  return (
    <div className="fh">
      <span className="fh-title">{icon && <Icon name={icon} size={20} />}<h2>{title}</h2><HeadingExtras count={count} hint={hint} /></span>
      {actions}
    </div>
  );
}

export interface DataListColumn {
  /** the column heading; leave every label out to drop the heading row */
  label?: ReactNode;
  /** a grid track: `minmax(0, 1fr)`, `120px`, `auto` */
  width: string;
  /** right-align the column (states and actions at the end of the row) */
  end?: boolean;
}

export interface DataListGroup<T> {
  key: string;
  title: ReactNode;
  /** shown at the right of the group row; the number of rows when left out */
  meta?: ReactNode;
  rows: T[];
}

/**
 * Every list of the app: columns set once (`columns`), an optional heading row, rows (or `groups` of rows with a count),
 * a row that opens its item (click, Enter or Space; arrow keys move between rows), the open row marked
 * (`selected`), `footer` for the pager and `empty` shown inside the list when there is nothing in it.
 */
export function DataList<T>({ label, columns, rows, groups, rowKey, cells, onOpen, selected, footer, empty, rowTitle, wide }: {
  /** many columns: fold into two on narrow screens */
  wide?: boolean;
  label: string; columns: DataListColumn[]; rows?: T[]; groups?: DataListGroup<T>[];
  rowKey: (row: T) => string; cells: (row: T) => ReactNode[]; onOpen?: (row: T) => void; selected?: string | null;
  footer?: ReactNode; empty?: ReactNode; rowTitle?: (row: T) => string;
}) {
  const style = { '--cols': columns.map((c) => c.width).join(' ') } as CSSProperties;
  const all = groups ? groups.flatMap((g) => g.rows) : rows ?? [];
  const move = (e: React.KeyboardEvent<HTMLElement>) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const list = [...(e.currentTarget.closest('.dl')?.querySelectorAll<HTMLElement>('.dl-row') ?? [])];
    const next = list[list.indexOf(e.currentTarget) + (e.key === 'ArrowDown' ? 1 : -1)];
    if (next) { e.preventDefault(); next.focus(); }
  };
  const row = (r: T) => {
    const key = rowKey(r);
    const content = cells(r).map((c, i) => <div key={i} className={`dl-cell${columns[i]?.end ? ' end' : ''}`}>{c}</div>);
    if (!onOpen) return <div key={key} className="dl-row" role="listitem">{content}</div>;
    const open = () => onOpen(r);
    return (
      <div key={key} className={`dl-row is-action${selected === key ? ' is-selected' : ''}`} role="option" tabIndex={0}
           aria-selected={selected === key} title={rowTitle?.(r)} onClick={open}
           onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } else move(e); }}>
        {content}
      </div>
    );
  };
  return (
    <div className={`dl${wide ? ' dl-wide' : ''}`} style={style}>
      {columns.some((c) => c.label) && (
        <div className="dl-head" aria-hidden>
          {columns.map((c, i) => <span key={i} className={c.end ? 'end' : undefined}>{c.label}</span>)}
        </div>
      )}
      <div role={onOpen ? 'listbox' : 'list'} aria-label={label}>
        {groups
          ? groups.map((g) => (
            <div key={g.key} role="group" aria-label={typeof g.title === 'string' ? g.title : undefined}>
              <div className="dl-group"><span className="grow">{g.title}</span>{g.meta ?? <span className="count">{g.rows.length}</span>}</div>
              {g.rows.map(row)}
            </div>
          ))
          : all.map(row)}
      </div>
      {all.length === 0 && empty}
      {footer && <div className="dl-foot">{footer}</div>}
    </div>
  );
}

/**
 * The filter bar above every list. The order is fixed by its slots: search first, then on/off toggles, then the lists
 * in the order Status, Area, Severity or Priority (`level`), Category, then any other (`more`), and the result count and
 * actions at the end. A page fills the slots it has; it cannot change the order.
 */
export function FilterBar({ label = 'Filters', search, toggles, status, area, level, category, more, count, actions }: {
  label?: string; search?: ReactNode; toggles?: ReactNode; status?: ReactNode; area?: ReactNode; level?: ReactNode;
  category?: ReactNode; more?: ReactNode; count?: ReactNode; actions?: ReactNode;
}) {
  const has = (n: ReactNode) => n !== undefined && n !== null && n !== false;
  const lists = [status, area, level, category, more].some(has);
  return (
    <div className="filters" role="group" aria-label={label}>
      {search}
      {toggles}
      {has(toggles) && lists && <span className="f-sep" aria-hidden />}
      {status}{area}{level}{category}{more}
      {(has(count) || has(actions)) && (
        <div className="f-end">
          {has(count) && <span className="f-count" aria-live="polite">{count}</span>}
          {actions}
        </div>
      )}
    </div>
  );
}

/** The search box of a filter bar: applied on Enter or when it loses focus, so the list does not reload on every key. */
export function SearchField({ value, onChange, placeholder, label = 'Search' }: {
  value: string; onChange: (v: string) => void; placeholder?: string; label?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { if (ref.current && document.activeElement !== ref.current) ref.current.value = value; }, [value]);
  return (
    <label className="f-search">
      <Icon name="search" />
      <input ref={ref} type="search" defaultValue={value} placeholder={placeholder} aria-label={label}
             onKeyDown={(e) => e.key === 'Enter' && onChange(e.currentTarget.value)}
             onBlur={(e) => e.target.value !== value && onChange(e.target.value)} />
    </label>
  );
}

/** The main cell of a row: an optional lead (an icon tile, a mark), the title and a line of detail under it. */
export function RowMain({ lead, title, meta }: { lead?: ReactNode; title: ReactNode; meta?: ReactNode }) {
  return (
    <div className="dl-main">
      {lead}
      <div className="dl-text"><strong>{title}</strong>{meta && <span className="meta">{meta}</span>}</div>
    </div>
  );
}

/** Stat tiles side by side; `cols` fixes the number of columns (two on a narrow screen), otherwise they wrap. */
export function StatGroup({ children, cols, label, live }: { children: ReactNode; cols?: number; label?: string; live?: boolean }) {
  return (
    <div className="stats" aria-label={label} role={live ? 'status' : undefined}
         style={cols ? ({ '--cols': cols } as CSSProperties) : undefined}>
      {children}
    </div>
  );
}

export function SideMark({ side }: { side: 'B' | 'A' }) {
  return <span className={`side side-${side}`} title={side === 'B' ? 'Source application (B)' : 'Target application (A)'}>{side}</span>;
}

/** One cell per analysis dimension: the signature element of MIP. */
export function CoverageStrip({ coverage, compact }: { coverage: Record<string, Coverage | string>; compact?: boolean }) {
  return (
    <div className={`strip ${compact ? 'strip-compact' : ''}`} role="list" aria-label="Dimension coverage">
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

export interface LegendItem {
  label: ReactNode;
  /** a class that colours the swatch (`tone-on`, `cv-FULL`, `dashed`…) or a colour for it */
  swatch?: string;
  color?: string;
  /** a count after the label */
  value?: ReactNode;
  hint?: string;
}

/** What the colours of a chart or a grid mean: one swatch per entry. `large` for a legend that is itself a summary. */
export function Legend({ items, label = 'Legend', large }: { items: LegendItem[]; label?: string; large?: boolean }) {
  return (
    <div className={`legend${large ? ' large' : ''}`} aria-label={label}>
      {items.map((i, n) => (
        <span key={n} title={i.hint}>
          <span className={`sw${i.swatch ? ` ${i.swatch}` : ''}`} style={i.color ? ({ '--c': i.color } as CSSProperties) : undefined} />
          {i.label}
          {i.value != null && <strong>{i.value}</strong>}
        </span>
      ))}
    </div>
  );
}

export function CoverageLegend() {
  return <Legend items={(['FULL', 'PARTIAL', 'NONE', 'NOT_APPLICABLE'] as const).map((c) => ({ label: COVERAGE_LABEL[c], swatch: `cv-${c}` }))} />;
}

/** The legend of the side-by-side views (Compare, Architecture): what works where. */
export function PresenceLegend({ partial = 'Partial', none = 'No equivalent' }: { partial?: string; none?: string }) {
  return (
    <Legend items={[
      { label: 'Works here', swatch: 'tone-on' }, { label: 'Does not work here', swatch: 'tone-off' },
      { label: partial, swatch: 'tone-partial' }, { label: none, swatch: 'dashed' },
    ]} />
  );
}

export type TileTone = Tone | 'accent';

/** An icon on a tinted square, at the start of a row, a card or an empty state. */
export function IconTile({ icon, tone = 'accent' }: { icon: IconName; tone?: TileTone }) {
  return <span className={`itile tone-${tone}`} aria-hidden><Icon name={icon} size={20} /></span>;
}

/**
 * A message across the page, in a tone: an icon, a lead word or two (`title`; `verdict` makes it large), the message
 * and what to do about it (`actions`).
 */
export function Banner({ tone, icon, title, verdict, actions, children }: {
  tone: Tone; icon?: IconName; title?: ReactNode; verdict?: boolean; actions?: ReactNode; children?: ReactNode;
}) {
  return (
    <div className={`banner tone-${tone}${verdict ? ' banner-verdict' : ''}`} role="status">
      {icon && <Icon name={icon} size={18} />}
      {title && <strong>{title}</strong>}
      {children}
      {actions}
    </div>
  );
}

/** How a set divides over the states of one kind, as one bar (the migration status of features by default). */
export function StatusBar({ dist, total, kind = 'status', order = STATUS_ORDER, label = 'Status distribution' }: {
  dist: Record<string, number>; total?: number; kind?: StateKind; order?: readonly string[]; label?: string;
}) {
  const sum = total ?? Object.values(dist).reduce((a, b) => a + b, 0);
  if (!sum) return <div className="statusbar empty" />;
  return (
    <div className="statusbar" role="img" aria-label={label}>
      {order.filter((s) => dist[s]).map((s) => (
        <span key={s} className="seg" style={{ flexGrow: dist[s], '--c': stateOf(kind, s).color } as CSSProperties}
              title={`${kind === 'status' ? STATUS_LABEL[s] : stateOf(kind, s).label}: ${dist[s]}`} />
      ))}
    </div>
  );
}

export function Confidence({ value }: { value: number }) {
  const v = Math.round(value * 100);
  const tone = v >= 85 ? 'good' : v >= 70 ? 'mid' : 'low';
  return (
    <span className={`conf conf-${tone}`} title="Analysis confidence">
      <span className="conf-bar"><span style={{ width: `${v}%` }} /></span>
      {v}%
    </span>
  );
}

/**
 * Prefixes of a feature description that become a small outlined badge; the value is the label shown. "Dane" and
 * "Integracje" are what analyses wrote before the backend wrote English: they are read until those analyses are gone.
 */
const DESCRIPTION_BADGES: Record<string, string> = {
  API: 'API', UI: 'UI', Data: 'DATA', Integration: 'INTEGRATION', Dane: 'DATA', Integracje: 'INTEGRATION',
};
const DESCRIPTION_PREFIX = new RegExp(`^(${Object.keys(DESCRIPTION_BADGES).join('|')}):\\s*(.*)$`, 's');

/** A part of a feature description ("API: GET /x", "Integration: Stripe"): the prefix becomes a badge. */
export function DescriptionPart({ text }: { text: string }) {
  const m = DESCRIPTION_PREFIX.exec(text);
  return m ? <><span className="mini-badge">{DESCRIPTION_BADGES[m[1]]}</span>{m[2]}</> : <>{text}</>;
}

/** One piece of evidence: category, then where it was found. Used inside a grid or a list. */
export function EvidenceItem({ e }: { e: Partial<Evidence> }) {
  return (
    <div className="ev-item">
      <span className="mini-badge">{e.kind}</span>
      <div>
        <code className="path">{e.repository ? `${e.repository}/` : ''}{e.path}{e.line_start ? `:${e.line_start}` : ''}</code>
        <div className="ev-meta">
          {e.source_type && <span title="Where this evidence comes from">{e.source_type}</span>}
          {e.symbol && <span>{e.symbol}</span>}
          {e.excerpt && <span className="mono">{e.excerpt}</span>}
          {e.commit_sha && <span title={e.commit_sha}>commit <code>{shortSha(e.commit_sha)}</code></span>}
        </div>
      </div>
    </div>
  );
}

/** `boxed`: one rounded card, the category above each item and a hairline between items (as in the rationale). */
export function EvidenceList({ items, boxed }: { items: Partial<Evidence>[]; boxed?: boolean }) {
  if (!items.length) return <p className="muted">No evidence — this finding cannot be treated as fact.</p>;
  return (
    <ul className={`evidence ${boxed ? 'boxed' : ''}`}>
      {items.map((e, i) => <li key={e.id ?? i}><EvidenceItem e={e} /></li>)}
    </ul>
  );
}

/**
 * Evidence of two sides in one grid: items of the same category share a row, so what exists in B can be read
 * across to what exists in A. Within a category the items are paired in order.
 */
export function EvidencePairs({ left, right, leftEmpty, rightEmpty }: {
  left: Partial<Evidence>[]; right: Partial<Evidence>[]; leftEmpty: ReactNode; rightEmpty: ReactNode;
}) {
  const kinds = [...new Set([...left, ...right].map((e) => e.kind ?? ''))];
  const rows = kinds.flatMap((k) => {
    const l = left.filter((e) => (e.kind ?? '') === k), r = right.filter((e) => (e.kind ?? '') === k);
    return Array.from({ length: Math.max(l.length, r.length) }, (_, i) => [l[i], r[i]] as const);
  });
  return (
    <div className="ev-pairs">
      <h3 className="side-head"><SideMark side="B" /> Evidence in B</h3>
      <h3 className="side-head"><SideMark side="A" /> Evidence in A</h3>
      {rows.length === 0 && <div className="ev-row"><div className="ev-cell">{leftEmpty}</div><div className="ev-cell">{rightEmpty}</div></div>}
      {rows.map(([l, r], i) => (
        <div key={i} className="ev-row">
          <div className="ev-cell">{l ? <><SideMark side="B" /><EvidenceItem e={l} /></> : (i === 0 && !left.length ? leftEmpty : null)}</div>
          <div className="ev-cell">{r ? <><SideMark side="A" /><EvidenceItem e={r} /></> : (i === 0 && !right.length ? rightEmpty : null)}</div>
        </div>
      ))}
    </div>
  );
}

/** The footer of the open drawer; `undefined` outside a drawer, `null` while it is not mounted yet. */
const DrawerFootContext = createContext<HTMLElement | null | undefined>(undefined);

/**
 * A side panel. Under the title, `subtitle` carries the item's state and tags. The decisions taken on the item sit
 * in the footer, which stays in view while the content scrolls: pass them as `footer`, or render `DrawerFooter`
 * anywhere inside the content (a panel that is also shown outside a drawer does that).
 */
export function Drawer({ open, onClose, title, subtitle, children, wide, actions, footer }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; wide?: boolean;
  /** Controls for the header, to the left of the close button (not decisions: those go in the footer). */
  actions?: ReactNode;
  footer?: ReactNode;
}) {
  const ref = useRef<HTMLElement>(null);
  const [foot, setFoot] = useState<HTMLElement | null>(null);
  const titleId = useId();
  const close = useRef(onClose);
  close.current = onClose;
  // Runs on open/close only: a parent re-render must not steal focus from a field inside the drawer.
  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { close.current(); return; }
      if (e.key !== 'Tab' || !ref.current) return;
      // keep Tab inside the dialog
      const items = [...ref.current.querySelectorAll<HTMLElement>('a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])')];
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', onKey);
    ref.current?.focus();
    return () => { window.removeEventListener('keydown', onKey); opener?.focus?.(); };
  }, [open]);
  if (!open) return null;
  return (
    <div className="drawer-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className={`drawer ${wide ? 'drawer-wide' : ''}`} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} ref={ref}>
        <header className="drawer-head">
          <div className="drawer-title">
            <h2 id={titleId}>{title}</h2>
            {subtitle && <div className="drawer-sub">{subtitle}</div>}
          </div>
          <div className="drawer-actions">
            {actions}
            <button className="icon-btn" onClick={onClose} aria-label="Close"><Icon name="close" /></button>
          </div>
        </header>
        <div className="drawer-body"><DrawerFootContext.Provider value={foot}>{children}</DrawerFootContext.Provider></div>
        <footer className="drawer-foot" ref={setFoot}>{footer}</footer>
      </aside>
    </div>
  );
}

/**
 * Download a list as a file. Always in the page header, always the download icon and "Export <FORMAT>". A link when
 * the file has an address, a button when the page fetches it itself (`onClick`).
 */
export function ExportButton({ format, href, onClick }: { format: string; href?: string; onClick?: () => void }) {
  const body = <><Icon name="download" size={16} />Export {format}</>;
  return href
    ? <a className="btn" href={href} download>{body}</a>
    : <button type="button" className="btn" onClick={onClick}>{body}</button>;
}

/** Decision buttons: in the footer of the drawer around it, or in a row in place when there is no drawer. */
export function DrawerFooter({ children }: { children: ReactNode }) {
  const host = useContext(DrawerFootContext);
  if (host === undefined) return <div className="row-wrap">{children}</div>;
  return host ? createPortal(children, host) : null;
}

/**
 * A section of a side panel: the heading, and below it the content in one rounded card. `bare` for content that is
 * already a card (evidence, recommendation cards), so it is not boxed twice.
 */
export function DrawerSection({ title, icon, bare, cardClass, className, children }: {
  title: ReactNode; icon?: IconName | ReactNode; bare?: boolean; cardClass?: string; className?: string; children: ReactNode;
}) {
  return (
    <section className={`d-sec ${className ?? ''}`}>
      <h3 className="section-h">{typeof icon === 'string' ? <Icon name={icon} size={20} /> : icon}{title}</h3>
      {bare ? children : <div className={`d-sec-card ${cardClass ?? ''}`}>{children}</div>}
    </section>
  );
}

export interface TimelineEntry {
  id: string | number;
  at: string;
  /** colour of the icon tile and the dot: a state's tone; "ai" is drawn in the accent colour */
  tone: Tone;
  icon: IconName;
  title: ReactNode;
  subtitle?: ReactNode;
  detail?: ReactNode;
  extra?: ReactNode;
}

/**
 * Events on a rail: the date on the left (as `fmtDate` writes it, over two lines), a dot coloured by the kind of event,
 * and a white card with a tinted icon tile. The first entry (the newest) is marked.
 */
export function TimelineCards({ entries }: { entries: TimelineEntry[] }) {
  return (
    <ol className="tl">
      {entries.map((e, i) => {
        const [day, time] = fmtDate(e.at).split(', ');
        return (
          <li key={e.id} className={`tl-item tl-${e.tone === 'ai' ? 'accent' : e.tone} ${i === 0 ? 'is-latest' : ''}`}>
            <time className="tl-time" dateTime={e.at}>
              <strong>{day}</strong>
              {time && <span className="small muted">{time}</span>}
            </time>
            <span className="tl-dot" aria-hidden />
            <article className="tl-card">
              <IconTile icon={e.icon} tone={e.tone === 'ai' ? 'accent' : e.tone} />
              <div className="tl-body">
                <strong>{e.title}</strong>
                {e.subtitle && <span className="small muted">{e.subtitle}</span>}
                {e.detail && <p className="small">{e.detail}</p>}
                {e.extra}
              </div>
            </article>
          </li>
        );
      })}
    </ol>
  );
}

/** Nothing to show yet: an icon, what is missing, why, and the one thing that fills it (`action`). */
export function Empty({ title, icon = 'inbox', action, children }: {
  title: string; icon?: IconName; action?: ReactNode; children?: ReactNode;
}) {
  return (
    <div className="empty">
      <IconTile icon={icon} tone="neu" />
      <div className="empty-body">
        <h3>{title}</h3>
        {children}
        {action && <div className="empty-action">{action}</div>}
      </div>
    </div>
  );
}

export function ErrorNote({ error }: { error?: Error }) {
  if (!error) return null;
  return <div className="note error" role="alert"><Icon name="alert" size={16} /><span>{error.message}</span></div>;
}

export function Loading() {
  return <div className="loading" role="status"><Icon name="progress" size={16} stroke={2.4} className="spin" /> Loading…</div>;
}

export function Pager({ page, total, limit, onPage }: { page: number; total: number; limit: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / limit));
  if (pages <= 1) return null;
  return (
    <div className="pager">
      <button className="btn ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
      <span>Page {page} of {pages}</span>
      <button className="btn ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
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
