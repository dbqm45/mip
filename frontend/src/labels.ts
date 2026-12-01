// Polish labels for API enums.

export const STATUS_LABEL: Record<string, string> = {
  NOT_STARTED: 'Nieprzeniesione',
  IDENTIFIED: 'Zidentyfikowane',
  PARTIALLY_MIGRATED: 'Częściowo',
  IMPLEMENTED: 'Zaimplementowane',
  FUNCTIONALLY_VERIFIED: 'Zweryfikowane',
  DIFFERENT_BY_DESIGN: 'Świadoma różnica',
  REQUIRES_REVIEW: 'Do przeglądu',
};

export const STATUS_HINT: Record<string, string> = {
  NOT_STARTED: 'Nie znaleziono implementacji w A',
  IDENTIFIED: 'Funkcjonalność wykryta i opisana',
  PARTIALLY_MIGRATED: 'Część zakresu istnieje w A',
  IMPLEMENTED: 'Implementacja istnieje, brak dowodu z testów',
  FUNCTIONALLY_VERIFIED: 'Pozytywny wynik testów na analizowanym snapshotcie A',
  DIFFERENT_BY_DESIGN: 'Różnica zaakceptowana przez człowieka',
  REQUIRES_REVIEW: 'Niepewne mapowanie — wymaga decyzji człowieka',
};

// Order used for stacked bars and legends: from done to not done.
export const STATUS_ORDER = [
  'FUNCTIONALLY_VERIFIED', 'IMPLEMENTED', 'DIFFERENT_BY_DESIGN', 'PARTIALLY_MIGRATED', 'REQUIRES_REVIEW', 'NOT_STARTED', 'IDENTIFIED',
];

export const DIMENSIONS = ['API', 'BACKEND', 'FRONTEND', 'DATA', 'INTEGRATION', 'SECURITY', 'TESTING'] as const;

export const DIMENSION_LABEL: Record<string, string> = {
  FUNCTIONAL: 'Funkcjonalność',
  BACKEND: 'Backend',
  API: 'API',
  FRONTEND: 'Frontend',
  DATA: 'Dane',
  INTEGRATION: 'Integracje',
  SECURITY: 'Bezpieczeństwo',
  CONFIGURATION: 'Konfiguracja',
  TESTING: 'Testy',
};

export const COVERAGE_LABEL: Record<string, string> = {
  FULL: 'pełne pokrycie',
  PARTIAL: 'częściowe pokrycie',
  NONE: 'brak w A',
  NOT_APPLICABLE: 'nie dotyczy',
};

export const RELATION_LABEL: Record<string, string> = {
  ONE_TO_ONE: '1 : 1',
  ONE_TO_MANY: '1 : N',
  MANY_TO_ONE: 'N : 1',
  MANY_TO_MANY: 'N : M',
  NO_EQUIVALENT: 'brak odpowiednika',
};

export const REVIEW_LABEL: Record<string, string> = {
  PENDING: 'Czeka na decyzję',
  ACCEPTED: 'Zaakceptowane',
  REJECTED: 'Odrzucone',
  DIFFERENT_BY_DESIGN: 'Świadoma różnica',
  NEEDS_REVIEW: 'Wymaga analizy',
  NOT_REQUIRED: 'Bez przeglądu',
};

export const DECISION_LABEL: Record<string, string> = {
  ACCEPT_MAPPING: 'Akceptuj mapowanie',
  REJECT_MAPPING: 'Odrzuć mapowanie',
  DIFFERENT_BY_DESIGN: 'Świadoma różnica',
  NEEDS_REVIEW: 'Wymaga analizy',
};

export const SEVERITY_LABEL: Record<string, string> = { CRITICAL: 'Krytyczna', HIGH: 'Wysoka', MEDIUM: 'Średnia', LOW: 'Niska' };
export const GAP_STATUS_LABEL: Record<string, string> = {
  OPEN: 'Otwarta', IN_PROGRESS: 'W realizacji', RESOLVED: 'Rozwiązana', ACCEPTED: 'Zaakceptowana różnica',
};
export const REC_STATUS_LABEL: Record<string, string> = {
  PROPOSED: 'Zaproponowana', APPROVED: 'Zatwierdzona', IN_PROGRESS: 'W realizacji', DONE: 'Zrobiona', REJECTED: 'Odrzucona',
};
export const RUN_STATUS_LABEL: Record<string, string> = {
  QUEUED: 'W kolejce', RUNNING: 'W toku', COMPLETED: 'Zakończona', FAILED: 'Błąd',
  PASSED: 'Zaliczona', ERROR: 'Błąd wykonania',
};
export const TEST_RESULT_LABEL: Record<string, string> = {
  QUEUED: 'W kolejce', RUNNING: 'W toku', PASSED: 'Zaliczona', FAILED: 'Niezaliczona', ERROR: 'Błąd wykonania',
};
export const AGENT_LABEL: Record<string, string> = {
  architecture_discovery: 'Architektura',
  feature_discovery: 'Odkrywanie funkcjonalności',
  semantic_mapping: 'Mapowanie semantyczne',
  gap_analysis: 'Analiza luk',
  recommendation: 'Rekomendacje',
};

export const pct = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`);

export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString('pl-PL', { dateStyle: 'short', timeStyle: 'short' }) : '—';

export const fmtUsd = (v: number | null | undefined) => {
  if (v == null) return '—';
  if (v === 0) return '$0';
  if (v < 0.01) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(2)}`;
};

export const fmtTokens = (n: number | null | undefined) => {
  if (n == null) return '—';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} mln`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)} tys.`;
  return String(n);
};

export const shortSha = (s: string | null | undefined) => (s ? s.replace(/^tree-/, '').slice(0, 10) : '—');
