// Stroke icons in the Soft style (24px grid, 1.8 stroke). Decorative unless a label is given.

const PATHS: Record<string, string[]> = {
  overview: ['M4 13h4l1.5 3h5L16 13h4', 'M5 5h14l1 8v6H4v-6z'],
  mapping: ['M4 7h11l-3-3', 'M20 17H9l3 3', 'M15 7l-3 3', 'M9 17l3-3'],
  compare: ['M3 5h7v14H3z', 'M14 5h7v14h-7z', 'M10 12h4'],
  architecture: ['M4 4h6v5H4z', 'M14 4h6v5h-6z', 'M9 15h6v5H9z', 'M7 9v3h10V9', 'M12 12v3'],
  features: ['M8 6h12M8 12h12M8 18h12', 'M4 6h.01M4 12h.01M4 18h.01'],
  gaps: ['M12 4 3 20h18z', 'M12 10v4', 'M12 17h.01'],
  backlog: ['M9 6h11M9 12h11M9 18h11', 'M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2'],
  verification: ['M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', 'M8.5 12l2.5 2.5 4.5-5'],
  history: ['M3 12a9 9 0 1 0 3-6.7', 'M3 4v4h4', 'M12 8v4l3 2'],
  setup: ['M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12', 'M14 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M8 12a2 2 0 1 0 4 0a2 2 0 1 0 -4 0', 'M16 18a2 2 0 1 0 4 0a2 2 0 1 0 -4 0'],
  search: ['M4 11a7 7 0 1 0 14 0a7 7 0 1 0 -14 0', 'm20 20-3.5-3.5'],
  back: ['m15 6-6 6 6 6'],
  forward: ['m9 6 6 6-6 6'],
  arrow: ['M5 12h14', 'm13 6 6 6-6 6'],
  clock: ['M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16', 'M12 8v4l3 2'],
  chevronDown: ['m7 10 5 5 5-5'],
  check: ['M5 12.5l4.5 4.5L19 7.5'],
  // the five migration states: covered (check), partial (half), differs (neq), missing (empty), by design (ban)
  half: ['M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16', '*M12 4a8 8 0 0 1 0 16z'],
  neq: ['M6 9h12M6 15h12M15 5l-6 14'],
  empty: ['~M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16'],
  ban: ['M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16', 'M6.5 6.5l11 11'],
  checkDouble: ['M2 12.5l4.5 4.5L16 7.5', 'M10.5 16.5l1 .5L22 7.5'],
  dash: ['M6 12h12'],
  progress: ['M12 3a9 9 0 1 1 -9 9'],
  wait: ['M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18', 'M12 7v5l3 2'],
  cross: ['M6 6l12 12M18 6 6 18'],
  alert: ['M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18', 'M12 8v5', 'M12 16h.01'],
  sparkle: ['M10 3.5c.6 3.6 2.4 5.4 6 6-3.6.6-5.4 2.4-6 6-.6-3.6-2.4-5.4-6-6 3.6-.6 5.4-2.4 6-6z', 'M18 13.5c.3 1.8 1.2 2.7 3 3-1.8.3-2.7 1.2-3 3-.3-1.8-1.2-2.7-3-3 1.8-.3 2.7-1.2 3-3z'],
  play: ['M7 5v14l11-7z'],
  plus: ['M12 5v14M5 12h14'],
  close: ['M6 6l12 12M18 6 6 18'],
  file: ['M7 3h7l5 5v13H7z', 'M14 3v5h5'],
  repo: ['M6 3h12v18l-6-4-6 4z'],
  download: ['M12 4v11', 'M7 10l5 5 5-5', 'M5 20h14'],
  home: ['M4 11l8-7 8 7', 'M6 10v10h12V10', 'M10 20v-5h4v5'],
  inbox: ['M4 13l2-8h12l2 8', 'M4 13v6h16v-6', 'M4 13h5l1 2h4l1-2h5'],
  flag: ['M5 21V4', 'M5 4h12l-2.5 4L17 12H5'],
  user: ['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M5 20c1.2-3.3 3.8-5 7-5s5.8 1.7 7 5'],
  upload: ['M12 16V5', 'M7 10l5-5 5 5', 'M5 19h14'],
  help: ['M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18', 'M9.6 9.3a2.5 2.5 0 0 1 4.8 1c0 1.7-2.4 2.2-2.4 3.7', 'M12 17h.01'],
  timeline: ['M6 3v18', 'M11 7h9', 'M11 12h6', 'M11 17h9'],
  coin: ['M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18', 'M14.5 9.5c-.5-1-1.4-1.5-2.5-1.5-1.5 0-2.5.8-2.5 2s1 1.6 2.5 2 2.5.9 2.5 2-1 2-2.5 2c-1.2 0-2.1-.6-2.6-1.6', 'M12 6.5v1.5M12 16v1.5'],
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18, stroke = 1.8, label, className }: {
  name: IconName; size?: number; stroke?: number; label?: string; className?: string;
}) {
  const fill = name === 'play' ? 'currentColor' : 'none';
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill={fill} stroke="currentColor" strokeWidth={stroke}
         strokeLinecap="round" strokeLinejoin="round" className={className}
         {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}>
      {PATHS[name].map((d, i) => d[0] === '*'
        ? <path key={i} d={d.slice(1)} fill="currentColor" stroke="none" /> // a filled shape
        : d[0] === '~' ? <path key={i} d={d.slice(1)} strokeDasharray="3 3.3" /> // a dashed outline
          : <path key={i} d={d} />)}
    </svg>
  );
}

/** MIP mark: B, a dotted line, A (the source flows into the target). */
export function MipMark({ size = 34 }: { size?: number }) {
  return (
    <span className="mip-mark" aria-hidden>
      <svg width={size} height={size * 22 / 34} viewBox="0 0 34 22" fill="none">
        <circle cx="6" cy="11" r="6" fill="currentColor" />
        <path d="M12 11h10" stroke="currentColor" strokeWidth="2" strokeDasharray="2 3" strokeLinecap="round" />
        <circle cx="28" cy="11" r="5" stroke="currentColor" strokeWidth="2" />
      </svg>
    </span>
  );
}
