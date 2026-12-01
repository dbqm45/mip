// Typed client for the MIP REST API (/api/v1).

export type Role = 'SOURCE' | 'TARGET';
export type MigrationStatus =
  | 'NOT_STARTED' | 'IDENTIFIED' | 'PARTIALLY_MIGRATED' | 'IMPLEMENTED'
  | 'FUNCTIONALLY_VERIFIED' | 'DIFFERENT_BY_DESIGN' | 'REQUIRES_REVIEW';
export type Coverage = 'FULL' | 'PARTIAL' | 'NONE' | 'NOT_APPLICABLE';
export type Decision = 'ACCEPT_MAPPING' | 'REJECT_MAPPING' | 'DIFFERENT_BY_DESIGN' | 'NEEDS_REVIEW';

export interface Page<T> { items: T[]; total: number; page: number; limit: number }

export interface ProjectSummary {
  id: string; name: string; description: string | null; config: Record<string, unknown>;
  created_at: string; updated_at: string; applications: number; repositories: number;
  source_features: number; progress: number | null; last_analysis_status: string | null; last_analysis_at: string | null;
}
export interface Application { id: string; project_id: string; name: string; role: Role; description: string | null }
export interface Service { id: string; name: string; path: string; kind: string | null; language: string | null; framework: string | null }
export interface Snapshot {
  id: string; repository_id: string; commit_sha: string | null; branch: string | null; status: string;
  error: string | null; stats: Record<string, any>; scanned_at: string | null; created_at: string; services: Service[];
}
export interface Repository {
  id: string; application_id: string; name: string; provider_url: string; default_branch: string | null;
  kind: string; latest_snapshot: Snapshot | null;
}
export interface Evidence {
  id: string; kind: string; repository: string | null; commit_sha: string | null; path: string; symbol: string | null;
  line_start: number | null; line_end: number | null; excerpt: string | null;
}
export interface Feature {
  id: string; application_id: string; key: string; name: string; description: string | null;
  business_capability: string | null; status: MigrationStatus; confidence: number;
  components: Record<string, any>; active: boolean; manual: boolean; evidence_count: number;
}
export interface FeatureDetail extends Feature {
  evidence: Evidence[]; mapping_id: string | null;
  mapped_from: { mapping_id: string; feature_id: string; name: string; status: MigrationStatus }[];
}
export interface FeatureRef { id: string; key: string; name: string; status: MigrationStatus; business_capability: string | null }
export interface Mapping {
  id: string; analysis_run_id: string; source_feature: FeatureRef; relation_type: string; confidence: number;
  rationale: string | null; review_required: boolean; review_status: string;
  candidates: { feature: FeatureRef; score: number | null; coverage: Coverage; reason: string | null }[];
  coverage: Record<string, Coverage>; open_gaps: number;
  method: 'heuristic' | 'llm' | 'heuristic_fallback' | null;
  findings: LlmFinding[];
  llm_usage: LlmUsage | null;
}
export interface LlmUsage {
  model: string | null; input_tokens: number; output_tokens: number; cache_read_input_tokens: number;
  cache_creation_input_tokens: number; total_tokens: number; cost_usd: number | null;
}
export interface LlmFinding {
  dimension: string; severity: string; description: string; intentional_difference_suspected: boolean;
  source_path: string; source_line: number | null; target_path: string | null; target_line: number | null;
}
export type MappingProvider = 'heuristic' | 'anthropic' | 'demo';
export interface DemoState { project_id: string | null; loading: boolean; status?: string }
export interface DecisionRec { id: string; mapping_id: string | null; decision: Decision; comment: string | null; reviewer: string; created_at: string; source_feature_id: string }
export interface MappingDetail extends Mapping {
  decisions: DecisionRec[]; source_evidence: Evidence[]; target_evidence: Record<string, Evidence[]>;
}
export interface Gap {
  id: string; mapping_id: string; category: string; severity: string; status: string; title: string;
  description: string | null; business_impact: string | null; technical_impact: string | null; confidence: number;
  feature: FeatureRef; recommendations: number;
}
export interface Recommendation {
  id: string; gap_id: string; title: string; description: string | null; priority: string; status: string;
  assignee: string | null; acceptance_criteria: string[]; suggested_tests: string[]; dependencies: string[]; updated_at: string;
}
export interface GapDetail extends Gap { evidence_refs: Partial<Evidence>[]; recommendation_items: Recommendation[] }
export interface RecommendationCtx extends Recommendation { gap_title: string; gap_category: string; gap_severity: string; feature: FeatureRef }
export interface AnalysisRun {
  id: string; project_id: string; status: string; source_application_id: string; target_application_id: string;
  scope: string[]; snapshots: Record<string, any>; config: Record<string, any>; summary: Record<string, any>;
  error: string | null; started_at: string | null; finished_at: string | null; created_at: string;
}
export interface AgentRun {
  id: string; agent_name: string; model: string; prompt_version: string | null; status: string;
  input_summary: Record<string, any>; output_summary: Record<string, any>; rejected_outputs: number;
  error: string | null; started_at: string | null; finished_at: string | null;
}
export interface VerificationRun {
  id: string; feature_id: string; repository_id: string | null; result: string; commit_sha: string | null;
  environment: string | null; test_suite: string | null; command: string | null; exit_code: number | null;
  output: string | null; started_at: string | null; finished_at: string | null; created_at: string;
  feature_name?: string; feature_key?: string; on_current_snapshot?: boolean;
}
export interface Dashboard {
  project: { id: string; name: string };
  applications: Partial<Record<Role, { id: string; name: string; repositories: number }>>;
  latest_analysis: null | { id: string; finished_at: string; scope: string[]; source_commits: string[]; target_commits: string[] };
  running_analysis: null | { id: string; status: string };
  last_failed_analysis: null | { id: string; error: string | null };
  llm_usage?: null | {
    analyses: number; calls: number; total_tokens: number; input_tokens: number; output_tokens: number;
    cache_read_input_tokens: number; cache_creation_input_tokens: number; cost_usd: number; last_analysis_cost_usd: number;
  };
  kpi?: {
    source_features: number; target_features: number; progress: number; verified_pct: number; implemented_pct: number;
    partial_pct: number; missing_pct: number; review_pending: number; open_gaps: number; critical_gaps: number;
    evidence_ratio: number; recommendations: number;
  };
  status_distribution?: Record<string, number>;
  capabilities?: { name: string; features: number; progress: number; statuses: Record<string, number> }[];
  gaps_by_category?: Record<string, number>;
  gaps_by_severity?: Record<string, number>;
  coverage_by_dimension?: Record<string, Record<Coverage, number>>;
  relations?: Record<string, number>;
  recommendations_by_status?: Record<string, number>;
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) { super(message); }
}

const USER_KEY = 'mip.user';
export function getUser(): string {
  try { return localStorage.getItem(USER_KEY) || ''; } catch { return ''; }
}
export function setUser(u: string) {
  try { localStorage.setItem(USER_KEY, u); } catch { /* storage unavailable */ }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const user = getUser();
  if (user) headers['X-User'] = user;
  const res = await fetch(`/api/v1${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error ?? {};
    const detail = Array.isArray(err.details) ? ': ' + err.details.map((d: any) => `${(d.loc || []).slice(1).join('.')} ${d.msg}`).join('; ') : '';
    throw new ApiError(res.status, err.code ?? 'http_error', (err.message ?? `HTTP ${res.status}`) + detail, err.details);
  }
  return data as T;
}

const qs = (p: Record<string, string | number | boolean | undefined | null>) => {
  const s = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') s.set(k, String(v)); });
  const str = s.toString();
  return str ? `?${str}` : '';
};

export const api = {
  projects: () => req<ProjectSummary[]>('GET', '/projects'),
  demo: () => req<DemoState>('GET', '/demo'),
  loadDemo: () => req<DemoState>('POST', '/demo'),
  project: (id: string) => req<ProjectSummary>('GET', `/projects/${id}`),
  createProject: (b: { name: string; description?: string }) => req<ProjectSummary>('POST', '/projects', b),
  updateProject: (id: string, b: Partial<{ name: string; description: string; config: Record<string, unknown> }>) =>
    req<ProjectSummary>('PATCH', `/projects/${id}`, b),
  deleteProject: (id: string) => req<void>('DELETE', `/projects/${id}`),

  applications: (pid: string) => req<Application[]>('GET', `/projects/${pid}/applications`),
  createApplication: (pid: string, b: { name: string; role: Role; description?: string }) =>
    req<Application>('POST', `/projects/${pid}/applications`, b),
  repositories: (aid: string) => req<Repository[]>('GET', `/applications/${aid}/repositories`),
  createRepository: (aid: string, b: { name: string; provider_url: string; default_branch?: string; kind: string }) =>
    req<Repository>('POST', `/applications/${aid}/repositories`, b),
  deleteRepository: (rid: string) => req<void>('DELETE', `/repositories/${rid}`),
  scan: (rid: string) => req<{ id: string }>('POST', `/repositories/${rid}/scans`, {}),
  snapshots: (rid: string) => req<Snapshot[]>('GET', `/repositories/${rid}/snapshots`),

  startAnalysis: (pid: string, b: {
    source_application_id: string; target_application_id: string; analysis_scope: string[]; mapping_provider?: MappingProvider;
  }) =>
    req<{ analysis_id: string; status: string }>('POST', `/projects/${pid}/analyses`, b),
  analyses: (pid: string) => req<AnalysisRun[]>('GET', `/projects/${pid}/analyses`),
  analysis: (id: string) => req<AnalysisRun>('GET', `/analyses/${id}`),
  agents: (id: string) => req<AgentRun[]>('GET', `/analysis-runs/${id}/agents`),

  dashboard: (pid: string) => req<Dashboard>('GET', `/projects/${pid}/dashboard`),
  capabilities: (pid: string) => req<string[]>('GET', `/projects/${pid}/capabilities`),

  features: (aid: string, p: { status?: string; capability?: string; q?: string; page?: number; limit?: number }) =>
    req<Page<Feature>>('GET', `/applications/${aid}/features${qs(p)}`),
  feature: (id: string) => req<FeatureDetail>('GET', `/features/${id}`),
  createFeature: (aid: string, b: { key: string; name: string; description?: string; business_capability?: string }) =>
    req<Feature>('POST', `/applications/${aid}/features`, b),

  mappings: (pid: string, p: Record<string, string | number | boolean | undefined>) =>
    req<Page<Mapping>>('GET', `/projects/${pid}/mappings${qs(p)}`),
  mapping: (id: string) => req<MappingDetail>('GET', `/mappings/${id}`),
  review: (id: string, b: { decision: Decision; comment?: string }) => req<MappingDetail>('POST', `/mappings/${id}/review`, b),
  decisions: (pid: string) => req<DecisionRec[]>('GET', `/projects/${pid}/decisions`),

  gaps: (pid: string, p: Record<string, string | number | undefined>) => req<Page<Gap>>('GET', `/projects/${pid}/gaps${qs(p)}`),
  gap: (id: string) => req<GapDetail>('GET', `/gaps/${id}`),
  updateGap: (id: string, status: string) => req<GapDetail>('PATCH', `/gaps/${id}`, { status }),
  recommendations: (pid: string, p: Record<string, string | number | undefined>) =>
    req<Page<RecommendationCtx>>('GET', `/projects/${pid}/recommendations${qs(p)}`),
  updateRecommendation: (id: string, b: Partial<{ status: string; assignee: string; priority: string }>) =>
    req<Recommendation>('PATCH', `/recommendations/${id}`, b),

  verify: (fid: string, b: { repository_id?: string; command: string; test_suite?: string }) =>
    req<{ id: string }>('POST', `/features/${fid}/verification-runs`, b),
  featureVerifications: (fid: string) => req<VerificationRun[]>('GET', `/features/${fid}/verification-runs`),
  projectVerifications: (pid: string) => req<VerificationRun[]>('GET', `/projects/${pid}/verification-runs`),
  exportUrl: (pid: string, format: 'csv' | 'json') => `/api/v1/projects/${pid}/export?format=${format}`,
};
