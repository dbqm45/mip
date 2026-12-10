// Typed client for the MIP REST API (/api/v1).

export type Role = 'SOURCE' | 'TARGET';
export type MigrationStatus =
  | 'NOT_STARTED' | 'IDENTIFIED' | 'PARTIALLY_MIGRATED' | 'IMPLEMENTED'
  | 'FUNCTIONALLY_VERIFIED' | 'DIFFERENT_BY_DESIGN' | 'REQUIRES_REVIEW';
export type Coverage = 'FULL' | 'PARTIAL' | 'NONE' | 'NOT_APPLICABLE';
export type Decision = 'ACCEPT_MAPPING' | 'REJECT_MAPPING' | 'DIFFERENT_BY_DESIGN' | 'NEEDS_REVIEW';

export interface Page<T> { items: T[]; total: number; page: number; limit: number }

const PAGE_SIZE = 500;
const MAX_PAGES = 40; // safety stop: 20 000 items

/** Loads all pages of a paged endpoint into one list; `total` stays the server's count so callers can tell if it was cut off. */
async function fetchAll<T>(load: (page: number) => Promise<Page<T>>): Promise<Page<T>> {
  const first = await load(1);
  const items = [...first.items];
  for (let page = 2; items.length < first.total && page <= MAX_PAGES; page++) {
    const next = await load(page);
    if (next.items.length === 0) break;
    items.push(...next.items);
  }
  return { items, total: first.total, page: 1, limit: items.length };
}

export interface ProjectSummary {
  id: string; name: string; description: string | null; config: Record<string, unknown>;
  created_at: string; updated_at: string; applications: number; repositories: number;
  source_features: number; progress: number | null; last_analysis_status: string | null; last_analysis_at: string | null;
}
/** What a user can reach in the interface of B and of A, and in how many clicks; compared by what the mapping says is the same. */
export interface UiJourneys {
  source: UiSide; target: UiSide; followed: boolean;
  counts: { REACHED: number; NOT_REACHED: number; NO_COUNTERPART: number };
  compare: {
    feature_key: string; feature: string; verdict: 'REACHED' | 'NOT_REACHED' | 'NO_COUNTERPART';
    source_journey: string[]; source_steps: number; targets: string[]; target_journey: string[] | null; target_steps: number | null;
  }[];
}
export interface UiSide {
  application: string | null; entries: string[]; say: string[]; stack: string[];
  screens: { path: string; component: string | null; calls: { method: string; path: string; operation: string | null }[] }[];
  operations: Record<string, { journey: string[]; steps: number; screens: string[] }>;
}
export interface AiSpend {
  month: string; spent_usd: number; month_budget_usd: number | null; run_budget_usd: number | null;
  share: number | null; alert: boolean; exhausted: boolean;
}
/** What the last scan of a repository could read and what it could not, in words. */
export interface Readability {
  repository: string; read_only: string; never_read: string[]; say: string[]; stack: string[];
  snapshot: { id: string; status: string; commit: string | null; scanned_at: string | null } | null;
  read: { type: string; files: number; reads: string }[];
  found: Record<string, number> | null;
  not_read: { type: string; files: number }[] | null;
  too_big: number | null;
}
/** A business capability (an area of the exit plan) with its other names and what it holds. */
export interface CapabilityRow {
  id: string; name: string; description: string | null; aliases: string[];
  features_source: number; features_target: number; requirements: number;
  /** why the features are in it: NAME (the scan's name), TABLE (an imported table), MAPPING (an accepted mapping), PERSON (a person) */
  membership: Partial<Record<'NAME' | 'TABLE' | 'MAPPING' | 'PERSON', number>>;
}
export interface Closure {
  closed: boolean; at?: string; by?: string; reason?: string | null;
  removed?: { evidence_excerpts: number; gap_excerpts: number; scan_snippets: number; feature_snippets: number };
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
  /** where it comes from: code, specification, configuration, documentation or test */
  source_type?: string;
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
export type TransformationType =
  | 'DIRECT_REPLACEMENT' | 'REIMPLEMENTATION' | 'ENHANCEMENT' | 'FUNCTIONAL_TRANSFORMATION' | 'RETIRED_BY_DESIGN';
export type RequirementStatus = 'IDENTIFIED' | 'REQUIRED' | 'IN_PROGRESS' | 'IMPLEMENTED' | 'VERIFIED' | 'ACCEPTED' | 'BLOCKED';
export type RequirementState = 'DRAFT' | 'APPROVED' | 'SATISFIED' | 'NEEDS_REVIEW' | 'WITHDRAWN' | 'CLOSED';
export type AssessmentOutcome =
  | 'EQUIVALENT' | 'EQUIVALENT_WITH_APPROVED_DEVIATIONS' | 'PARTIAL' | 'NOT_EQUIVALENT' | 'UNDETERMINED';
export type RequirementDecisionType =
  | 'APPROVE_REQUIREMENT' | 'WITHDRAW_REQUIREMENT' | 'ACCEPT_ASSESSMENT' | 'ACCEPT_DEVIATION'
  | 'RETIRE_BY_DESIGN' | 'BLOCK' | 'UNBLOCK' | 'REOPEN'
  | 'MARK_OUT_OF_SCOPE' | 'MARK_IN_SCOPE' | 'SET_SUNSET_BLOCKER' | 'SET_OWNER';
/** Can this feature move to the target? Derived by the server, never set by hand. */
export type FeatureVerdict = 'READY' | 'NEEDS_WORK' | 'BLOCKED' | 'UNKNOWN' | 'OUT_OF_SCOPE';
export type SunsetBlocker = 'YES' | 'NO' | 'UNKNOWN';
export type OwnerCertainty = 'CONFIRMED' | 'PROBABLE' | 'UNKNOWN';
export type QuestionWeight = 'BLOCKING' | 'LATER';
export type QuestionStatus = 'OPEN' | 'ANSWERED' | 'DROPPED';
export type Access = 'READ' | 'WRITE';
/** How sure the person who said it was. Nothing declared is a measurement. */
export type Certainty = 'STATED' | 'ASSUMED' | 'UNVERIFIED';
/** A group of people who use a feature, and what they may do there. It informs; it decides nothing. */
export interface FeatureUser { id: string; feature_id: string; user_group: string; access: Access; certainty: Certainty; source_note: string | null }
/** What a requirement waits for that a person declared. Open and stated or assumed, it holds the feature back; unverified, it does not. */
export interface Prerequisite {
  id: string; requirement_id: string; title: string; kind: 'INTERNAL' | 'EXTERNAL'; target_requirement_id: string | null;
  target_feature: string | null; team: string | null; external_ref: string | null; who: string; status: 'OPEN' | 'DONE' | 'DROPPED';
  certainty: Certainty; holds: boolean; source_note: string | null; closing_note: string | null;
}
/** A context of a requirement answered on its own (Transit, Home, Workplace); the feature can move only where every variant can. */
export interface Variant {
  id: string; requirement_id: string; name: string; outcome: AssessmentOutcome | null; rationale: string | null;
  verdict: FeatureVerdict; verdict_reason: string; open_questions: number; blocking_questions: number;
}
export interface Question {
  id: string; project_id: string; requirement_id: string; gap_id: string | null; variant_id: string | null; text: string; asked_of: string;
  weight: QuestionWeight; status: QuestionStatus; due: string | null; external_ref: string | null; answer: string | null;
  answer_source: string | null; answered_by: string | null; answered_at: string | null; drop_reason: string | null;
  created_by: string | null; created_at: string;
}
export interface RequirementSummary {
  id: string; transformation_type: TransformationType; transformation_proposed: boolean;
  migration_status: RequirementStatus; lifecycle_state: RequirementState; outcome: AssessmentOutcome | null; blocker: string | null;
}
export interface Assessment {
  id: string; analysis_run_id: string | null; outcome: AssessmentOutcome; confidence: number; rationale: string | null;
  differences: { gap_id: string; category: string; severity: string; title: string }[];
  source_commits: (string | null)[]; target_commits: (string | null)[]; superseded_by: string | null;
  created_by: string | null; created_at: string;
}
export interface Requirement {
  id: string; project_id: string; feature: FeatureRef; capability: string | null;
  transformation_type: TransformationType; transformation_proposed: boolean;
  migration_status: RequirementStatus; lifecycle_state: RequirementState; acceptance_criteria: string[];
  rationale: string | null; retirement: { reason: string; impact: string; decided_by: string; decided_at: string } | null;
  deviations: { category: string | null; comment: string; decided_by: string; decided_at: string }[];
  blocker: string | null; needs_input_from: string | null; approved_by: string | null; approved_role: string | null;
  approved_at: string | null; outcome: AssessmentOutcome | null; outcome_rationale: string | null; open_gaps: number;
  scope: 'IN_SCOPE' | 'OUT_OF_SCOPE'; scope_reason: string | null; sunset_blocker: SunsetBlocker; sunset_blocker_reason: string | null;
  owner_team: string | null; owner_source: string | null; owner_certainty: OwnerCertainty;
  open_questions: number; blocking_questions: number; verdict: FeatureVerdict; verdict_reason: string;
  variants: Variant[]; users: FeatureUser[]; usage: UsageRecord[]; prerequisites: Prerequisite[];
  /** view, process or other; and whether it was added by hand or imported (then its name and group can be corrected) */
  feature_kind: 'VIEW' | 'PROCESS' | 'OTHER'; feature_manual: boolean;
  /** what an inventory table said about it (priority, dependencies, notes, other columns): as written, unverified */
  inventory: { row: number; imported_by: string; imported_at: string; certainty: 'UNVERIFIED'; priority?: string; dependencies?: string;
    notes?: string; other?: Record<string, string> } | null;
}
export type InventoryField = 'name' | 'group' | 'owner' | 'priority' | 'dependencies' | 'sunset_blocker' | 'notes' | 'kind';
export interface InventoryRequest {
  table: string; mapping?: Partial<Record<InventoryField, string>>; carry_group?: boolean; default_kind?: 'VIEW' | 'PROCESS' | 'OTHER';
  leave_out_groups?: string[]; leave_out_reason?: string; dry_run?: boolean;
}
export interface InventoryResult {
  dry_run: boolean; delimiter: 'tab' | 'semicolon' | 'comma'; headers: string[]; mapping: Record<InventoryField, string | null>; rows: number;
  problems: { row: number; message: string }[]; groups: { name: string | null; rows: number }[]; new: number; known: number;
  owners: { confirmed: number; probable: number; none: number }; sunset_blocker: { YES: number; NO: number; unanswered: number };
  carried_group: number; left_out: number;
  preview: { row: number; group: string | null; name: string; owner: string | null; certainty: OwnerCertainty; sunset_blocker: string | null; known: boolean }[];
  /** only after a real import */
  created?: number; updated?: number; owners_set?: number; owners_kept?: number; sunset_set?: number; sunset_kept?: number; left_out_now?: number;
}
export interface RequirementDetail extends Requirement {
  assessments: Assessment[]; decisions: (Omit<DecisionRec, 'decision'> & { decision: string })[]; questions: Question[];
}
export interface RequirementDecisionBody {
  decision: RequirementDecisionType; comment?: string; transformation_type?: TransformationType;
  acceptance_criteria?: string[]; impact?: string; category?: string; needs_input_from?: string;
  sunset_blocker?: SunsetBlocker; owner_team?: string; owner_certainty?: 'CONFIRMED' | 'PROBABLE';
}
/** How much a feature of the source is still used, as somebody said it. */
export interface UsageRecord {
  id: string; feature_id: string; actions: number; window_days: number; last_seen: string | null; certainty: Certainty;
  source_note: string | null; created_by: string | null; created_at: string; said: string;
}
export interface ExitPlanItem {
  requirement_id: string; feature: string; feature_key: string; kind: string; capability: string | null; verdict: FeatureVerdict;
  verdict_reason: string; sunset_blocker: SunsetBlocker; owner_team: string | null; owner_certainty: OwnerCertainty;
  open_questions: number; blocking_questions: number; in_scope: boolean; at_risk: boolean; classified: boolean;
  variants: { name: string; verdict: FeatureVerdict; verdict_reason: string }[];
  users: { user_group: string; access: Access; certainty: Certainty }[];
  usage: { said: string; actions: number; window_days: number; certainty: Certainty } | null;
  prerequisites: { title: string; who: string; status: Prerequisite['status']; certainty: Certainty; holds: boolean }[];
}
export type VerdictCounts = Record<'READY' | 'NEEDS_WORK' | 'BLOCKED' | 'UNKNOWN', number>;
/** What can move, what stands and who it waits for (GET /projects/{id}/exit-plan). */
export interface ExitPlan {
  analysis: { id: string; finished_at: string | null; source_commits: (string | null)[]; target_commits: (string | null)[] } | null;
  deadline: string | null; days_left: number | null;
  counts: {
    total: number; in_scope: number; out_of_scope: number; verdicts: VerdictCounts; sunset_blocker: Record<SunsetBlocker, number>;
    classified: number; unclassified: number; at_risk: number; needs_owner: number;
  };
  groups: { name: string | null; in_scope: number; verdicts: VerdictCounts; sunset_blockers: number; at_risk: number; ready_to_commit: boolean; commit_blockers: string[] }[];
  waiting: { who: string; count: number; at_risk: number; items: { requirement_id: string; feature: string; feature_key: string; reason: string; verdict: FeatureVerdict; at_risk: boolean }[] }[];
  items: ExitPlanItem[];
}
/** Systems and teams outside the scan that features depend on, and the features that lean on them. */
export interface NotAnalysed {
  systems: { name: string; count: number; at_risk: number;
    features: { requirement_id: string; feature: string; feature_key: string; verdict: FeatureVerdict; at_risk: boolean; waiting_for: string; certainty: string }[] }[];
  features: number; at_risk: number;
}
export type RerunStage = 'architecture' | 'discovery' | 'mapping' | 'gaps';
export type StepStatus = 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED' | 'NEEDS_REVIEW' | 'BLOCKED' | 'FAILED' | 'SKIPPED';
export interface WorkflowStep {
  key: string; number: number; title: string; goal: string; scope: string; available: boolean; status: StepStatus;
  facts: { label: string; value: string | number }[]; issues: string[]; decisions_required: string[];
  confidence: number | null;
  /** finished in an analysis that stopped later: the result is there, and the run is not whole */
  partial: boolean;
  /** a few pieces of what the result of the step stands on, each with the feature it belongs to */
  evidence: (Evidence & { feature?: string })[];
  history: { analysis_id: string; status: StepStatus; reused: boolean; from_stage: RerunStage | null; finished_at: string | null; source_commits: (string | null)[]; target_commits: (string | null)[] }[];
}
export interface AssessmentWorkflow {
  analysis: { id: string; status: string; retry_from: RerunStage | null; from_stage: RerunStage | null; rerun_of: string | null; finished_at: string | null; source_commits: (string | null)[]; target_commits: (string | null)[] } | null;
  steps: WorkflowStep[];
  results: { outcomes: Record<string, number>; differences: { gap_id: string; category: string; severity: string; title: string; feature: string; requirement_id: string }[]; mappings: number };
  decision: { requirements: number; states: Record<string, number>; accepted: number; open: number };
}export type QueueKind = 'changed' | 'gone' | 'mapping' | 'approve' | 'accept' | 'blocked' | 'question';
export interface QueueItem {
  kind: QueueKind; label: string; feature: string; feature_key: string; capability: string | null; reason: string;
  requirement_id: string | null; mapping_id: string | null; confidence: number | null; open_gaps: number; outcome: AssessmentOutcome | null;
}
export interface DecisionQueue {
  analysis_id: string | null; commits: { source: (string | null)[]; target: (string | null)[] };
  counts: Partial<Record<QueueKind, number>>; total: number; items: QueueItem[];
}export type CriterionStatus = 'MET' | 'NOT_MET' | 'UNKNOWN';
export interface ReadinessCriterion {
  key: string; title: string; kind: 'derived' | 'attested'; status: CriterionStatus; detail: string; items: string[]; hint?: string;
  attestation: { status: 'MET' | 'NOT_MET'; comment: string; by: string; role: string; at: string; stale: boolean } | null;
}
export interface Readiness {
  verdict: 'READY' | 'NOT_READY' | 'UNDETERMINED'; counts: Record<CriterionStatus, number>; criteria: ReadinessCriterion[];
  analysis: { id: string; finished_at: string | null; source_commits: (string | null)[]; target_commits: (string | null)[] } | null;
}export interface RepositoryChanges {
  pending: { source: number; target: number }; repositories: string[];
  items: { id: string; side: 'SOURCE' | 'TARGET'; repository: string | null; branch: string | null; commit_sha: string | null; pusher: string | null; message: string | null; at: string }[];
}
export interface TimelineEvent {
  at: string; kind: 'analysis' | 'decision' | 'attestation' | 'change'; title: string; detail: string; actor: string | null;
  analysis_id: string | null; requirement_id: string | null;
  /** decision events only: the decision code, the decided feature and the comment */
  decision?: string; subject?: string | null; comment?: string | null;
}export interface ReferenceItem {
  id: string; name: string; description: string | null; area: string | null; status: 'FOUND' | 'MISSING'; how: 'auto' | 'manual'; score: number;
  feature: { id: string; name: string; key: string } | null; candidates: { feature_id: string; name: string; key: string; score: number }[];
  override_by: string | null;
}
export interface ReferenceCoverage {
  rows: number; found: number; missing: number; extra: number; coverage: number | null; target: number; meets_target: boolean | null;
  items: ReferenceItem[]; extras: { id: string; name: string; key: string; capability: string | null }[]; added?: number;
}export interface Mapping {
  requirement?: RequirementSummary | null;
  id: string; analysis_run_id: string; source_feature: FeatureRef; relation_type: string; confidence: number;
  rationale: string | null; review_required: boolean; review_status: string;
  edge_status: 'CONFIRMED' | 'CONFLICTING' | 'INFERRED';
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
/** Who the server thinks is calling: `auth` is `alb-oidc` when people sign in, `none` when the name is a claim (development). */
export interface AuditEvent {
  id: string; created_at: string; user: string; signed_in: boolean; method: string; route: string; path: string;
  status: number; request_id: string | null; summary: string | null;
}
export interface Me {
  auth: 'none' | 'alb-oidc' | 'dev'; name: string; email: string | null; groups: string[]; roles: string[];
  dev_groups: string[]; // dev sign-in only: the groups to choose among
  read_only: boolean; // a viewer: nothing can be changed
}
export interface DemoState { project_id: string | null; loading: boolean; status?: string; enabled?: boolean }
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
  assignee: string | null; ticket: string | null; acceptance_criteria: string[]; suggested_tests: string[]; dependencies: string[]; updated_at: string;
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

const GROUPS_KEY = 'mip.groups';
/** The groups a person signs in with in the dev sign-in (local work only; the server ignores them otherwise). */
export function getGroups(): string[] {
  try { return (localStorage.getItem(GROUPS_KEY) || '').split(',').filter(Boolean); } catch { return []; }
}
export function setGroups(g: string[]) {
  try { localStorage.setItem(GROUPS_KEY, g.join(',')); } catch { /* storage unavailable */ }
}

/** Who is asking, for the local sign-in; with the company sign-in the load balancer adds its own and these are ignored. */
function identityHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const user = getUser();
  if (user) headers['X-User'] = user;
  const groups = getGroups();
  if (groups.length) headers['X-Groups'] = groups.join(',');
  return headers;
}

/** A file from the server, saved by the browser. Fetched here (not a plain link) so that the local sign-in is sent too. */
async function saveFile(path: string, fallbackName: string): Promise<void> {
  const res = await fetch(`/api/v1${path}`, { headers: identityHeaders() });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error?.message ?? `HTTP ${res.status}`);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = /filename="?([^";]+)/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? fallbackName;
  a.click();
  URL.revokeObjectURL(url);
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...identityHeaders() };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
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
  me: () => req<Me>('GET', '/me'),
  audit: (p: Record<string, string | number | boolean | undefined>) => req<Page<AuditEvent>>('GET', `/audit${qs(p)}`),
  /** The history as a CSV file, saved by the browser. Fetched here (not a plain link) so that the local sign-in is sent too. */
  downloadAudit: (p: Record<string, string | number | boolean | undefined>) => saveFile(`/audit/export${qs(p)}`, 'mip-activity.csv'),
  /** The exit plan as a file for somebody who does not open the tool: a spreadsheet (CSV) or a report (Markdown). */
  downloadExitPlan: (pid: string, format: 'csv' | 'markdown') =>
    saveFile(`/projects/${pid}/exit-plan/export?format=${format}`, format === 'csv' ? 'exit-plan.csv' : 'exit-plan.md'),
  demo: () => req<DemoState>('GET', '/demo'),
  loadDemo: () => req<DemoState>('POST', '/demo'),
  project: (id: string) => req<ProjectSummary>('GET', `/projects/${id}`),
  capabilityList: (pid: string) => req<{ items: CapabilityRow[] }>('GET', `/projects/${pid}/areas`),
  renameCapability: (id: string, name: string) => req<CapabilityRow>('PATCH', `/capabilities/${id}`, { name }),
  /** Puts the capability into another one: its features and requirements move, its name stays as an alias. */
  mergeCapability: (id: string, into: string) => req<CapabilityRow>('POST', `/capabilities/${id}/merge`, { into }),
  readability: (repositoryId: string) => req<Readability>('GET', `/repositories/${repositoryId}/readability`),
  uiJourneys: (pid: string) => req<UiJourneys>('GET', `/projects/${pid}/ui-journeys`),
  /** What the calls to a language model cost this month against the limit of the month (alert at 80%). */
  aiSpend: () => req<AiSpend>('GET', '/ai/spend'),
  closure: (pid: string) => req<Closure>('GET', `/projects/${pid}/closure`),
  /** Closes the migration: the raw code the tool kept is removed. It can not be undone. */
  closeMigration: (pid: string, b: { confirm: string; reason?: string }) => req<Closure>('POST', `/projects/${pid}/closure`, b),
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
  rerun: (analysisId: string, fromStage: RerunStage) =>
    req<{ analysis_id: string; status: string }>('POST', `/analyses/${analysisId}/rerun`, { from_stage: fromStage }),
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
  /** Every mapping of the project, fetched page by page (the API caps a page at 500). */
  allMappings: (pid: string) => fetchAll((page) => api.mappings(pid, { page, limit: PAGE_SIZE })),
  /** Every feature of an application, fetched page by page. */
  allFeatures: (aid: string) => fetchAll((page) => api.features(aid, { page, limit: PAGE_SIZE })),
  review: (id: string, b: { decision: Decision; comment?: string; spent_seconds?: number }) => req<MappingDetail>('POST', `/mappings/${id}/review`, b),
  decisions: (pid: string) => req<DecisionRec[]>('GET', `/projects/${pid}/decisions`),

  assessmentWorkflow: (pid: string) => req<AssessmentWorkflow>('GET', `/projects/${pid}/assessment-workflow`),
  decisionQueue: (pid: string) => req<DecisionQueue>('GET', `/projects/${pid}/decision-queue`),
  readiness: (pid: string) => req<Readiness>('GET', `/projects/${pid}/replacement-readiness`),
  attest: (pid: string, b: { criterion: string; status: 'MET' | 'NOT_MET'; comment: string; role?: string }) =>
    req<Readiness>('POST', `/projects/${pid}/replacement-readiness/attestations`, b),
  changes: (pid: string) => req<RepositoryChanges>('GET', `/projects/${pid}/changes`),
  refresh: (pid: string) => req<{ analysis_id: string; status: string }>('POST', `/projects/${pid}/refresh`, {}),
  timeline: (pid: string, limit = 100) => req<TimelineEvent[]>('GET', `/projects/${pid}/timeline?limit=${limit}`),
  referenceCoverage: (pid: string) => req<ReferenceCoverage>('GET', `/projects/${pid}/reference-coverage`),
  importReferenceRows: (pid: string, b: { csv: string; replace: boolean }) =>
    req<ReferenceCoverage>('POST', `/projects/${pid}/reference-rows`, b),
  overrideReferenceRow: (id: string, b: { feature_id?: string; none?: boolean; clear?: boolean }) =>
    req<ReferenceCoverage>('PATCH', `/reference-rows/${id}`, b),
  deleteReferenceRow: (id: string) => req<void>('DELETE', `/reference-rows/${id}`),
  requirement: (id: string) => req<RequirementDetail>('GET', `/requirements/${id}`),
  decideRequirement: (id: string, b: RequirementDecisionBody) =>
    req<RequirementDetail>('POST', `/requirements/${id}/decisions`, b),
  exitPlan: (pid: string) => req<ExitPlan>('GET', `/projects/${pid}/exit-plan`),
  notAnalysed: (pid: string) => req<NotAnalysed>('GET', `/projects/${pid}/not-analysed`),
  importInventory: (pid: string, b: InventoryRequest) => req<InventoryResult>('POST', `/projects/${pid}/inventory`, b),
  recordAssessment: (requirementId: string, b: { outcome: Exclude<AssessmentOutcome, 'UNDETERMINED'>; rationale: string }) =>
    req<RequirementDetail>('POST', `/requirements/${requirementId}/assessments`, b),
  setExitDeadline: (pid: string, deadline: string | null) =>
    req<{ deadline: string | null; days_left: number | null }>('PUT', `/projects/${pid}/exit-deadline`, { deadline }),
  askQuestion: (requirementId: string, b: { text: string; asked_of: string; weight: QuestionWeight; due?: string; external_ref?: string; variant_id?: string }) =>
    req<Question>('POST', `/requirements/${requirementId}/questions`, b),
  editFeature: (id: string, b: { name?: string; business_capability?: string; kind?: 'VIEW' | 'PROCESS' | 'OTHER' }) =>
    req<Feature>('PATCH', `/features/${id}`, b),
  putUser: (requirementId: string, b: { user_group: string; access: Access; certainty: Certainty; source_note?: string }) =>
    req<FeatureUser>('POST', `/requirements/${requirementId}/users`, b),
  removeUser: (id: string) => req<void>('DELETE', `/users/${id}`),
  /** How much the feature is still used, said by a person; every record stays. */
  recordUsage: (requirementId: string, b: { actions: number; window_days: number; last_seen?: string; certainty: Certainty; source_note?: string }) =>
    req<UsageRecord>('POST', `/requirements/${requirementId}/usage`, b),
  addPrerequisite: (requirementId: string, b: {
    title: string; kind: Prerequisite['kind']; target_requirement_id?: string; team?: string; external_ref?: string; certainty: Certainty;
    source_note?: string;
  }) => req<Prerequisite>('POST', `/requirements/${requirementId}/prerequisites`, b),
  finishPrerequisite: (id: string, note: string) => req<Prerequisite>('POST', `/prerequisites/${id}/done`, { note }),
  dropPrerequisite: (id: string, reason: string) => req<Prerequisite>('POST', `/prerequisites/${id}/drop`, { reason }),
  addVariant: (requirementId: string, name: string) => req<Variant>('POST', `/requirements/${requirementId}/variants`, { name }),
  judgeVariant: (id: string, b: { outcome: Exclude<AssessmentOutcome, 'UNDETERMINED'> | null; rationale?: string }) =>
    req<Variant>('PUT', `/variants/${id}/assessment`, b),
  removeVariant: (id: string) => req<void>('DELETE', `/variants/${id}`),
  answerQuestion: (id: string, b: { answer: string; source: string }) => req<Question>('POST', `/questions/${id}/answer`, b),
  dropQuestion: (id: string, reason: string) => req<Question>('POST', `/questions/${id}/drop`, { reason }),

  gaps: (pid: string, p: Record<string, string | number | undefined>) => req<Page<Gap>>('GET', `/projects/${pid}/gaps${qs(p)}`),
  gap: (id: string) => req<GapDetail>('GET', `/gaps/${id}`),
  updateGap: (id: string, status: string) => req<GapDetail>('PATCH', `/gaps/${id}`, { status }),
  recommendations: (pid: string, p: Record<string, string | number | undefined>) =>
    req<Page<RecommendationCtx>>('GET', `/projects/${pid}/recommendations${qs(p)}`),
  /** Every task of the backlog, fetched page by page. */
  allRecommendations: (pid: string) => fetchAll((page) => api.recommendations(pid, { page, limit: PAGE_SIZE })),
  updateRecommendation: (id: string, b: Partial<{ status: string; assignee: string; ticket: string; priority: string }>) =>
    req<Recommendation>('PATCH', `/recommendations/${id}`, b),

  verify: (fid: string, b: { repository_id?: string; command: string; test_suite?: string }) =>
    req<{ id: string }>('POST', `/features/${fid}/verification-runs`, b),
  featureVerifications: (fid: string) => req<VerificationRun[]>('GET', `/features/${fid}/verification-runs`),
  projectVerifications: (pid: string) => req<VerificationRun[]>('GET', `/projects/${pid}/verification-runs`),
  exportUrl: (pid: string, format: 'csv' | 'json') => `/api/v1/projects/${pid}/export?format=${format}`,
};
