// English labels for API enums.
import type { IconName } from './components/icons';

/**
 * One name for one thing (the glossary of docs/design/02-system.html, section 11). A page uses these words, never a
 * synonym (the glossary lists the words these replace).
 */
export const TERMS = {
  /** a feature of B with nothing like it in A: the relation of a mapping, and the start of a gap's title */
  noEquivalent: 'No counterpart in A',
  /** the migration status of a feature of B with nothing in A */
  notMigrated: 'Missing in A',
  /** a difference people decided to keep: a state of a feature, a mapping, a gap or a requirement */
  intentionalDifference: 'By design',
  /** the action that records it */
  markIntentional: 'Mark as by design',
  /** the list of features someone else wrote down (a spreadsheet, an inventory), checked against what the tool found */
  referenceList: 'Reference list',
  /** a pair "this feature of B is that feature of A" the tool proposes and a person confirms */
  pairsToCheck: 'Pairs to check',
  /** the business area a feature belongs to ("Category" is only the kind of a gap) */
  area: 'Area',
  noArea: 'No area',
  /** the business domain a feature of B or A belongs to (an area is the group of a reference row or of the exit plan) */
  domain: 'Domain',
  noDomain: 'No domain',
} as const;

/** Where a feature works now, in Compare and Architecture (PresenceLegend): here, not here, partly, only on one side. */
export type Presence = 'on' | 'off' | 'partial' | 'plain';

/** The colour family of a state: done, in progress, needs a person, wrong, neutral, made by AI. */
export type Tone = 'ok' | 'pr' | 'wa' | 'bad' | 'neu' | 'ai';

export interface StateSpec {
  label: string;
  tone: Tone;
  icon: IconName;
  hint?: string;
  /** the icon turns: the state is still moving */
  spin?: boolean;
  /** colour of the state in a chart (a stacked bar) */
  color?: string;
  /** drawn outlined, in the colour of its tone: found, but nothing shows yet that it works */
  outline?: boolean;
  /** drawn with diagonal stripes in a bar: only part of it is there */
  hatch?: boolean;
}

/**
 * Every state the interface shows, in one place: for each kind (what is in that state) and each value its word, tone
 * and icon. A state is always shown as icon + word (`Pill`); a page never chooses colours of its own.
 */
export const STATES = {
  /** migration status of a feature of B */
  status: {
    FUNCTIONALLY_VERIFIED: { label: 'Covered · tested', tone: 'ok', icon: 'checkDouble', color: '#1f9d55', hint: 'A does the same as B, and a test of A passed' },
    IMPLEMENTED: { label: 'Covered · not tested', tone: 'ok', icon: 'check', color: '#c9ebd6', outline: true, hint: 'A seems to do the same: found in its code, but no test shows it works yet' },
    PARTIALLY_MIGRATED: { label: 'Partial', tone: 'wa', icon: 'half', color: '#e0a100', hatch: true, hint: 'A does part of it' },
    REQUIRES_REVIEW: { label: 'Differs', tone: 'pr', icon: 'neq', color: '#6b4eff', hint: 'A does it, but differently: a person should check' },
    NOT_STARTED: { label: TERMS.notMigrated, tone: 'bad', icon: 'empty', color: '#d6453d', hint: 'Nothing in A does this yet' },
    DIFFERENT_BY_DESIGN: { label: TERMS.intentionalDifference, tone: 'neu', icon: 'ban', color: '#bdb8ae', hint: 'Left out or changed on purpose' },
    IDENTIFIED: { label: 'Not compared yet', tone: 'neu', icon: 'dash', color: '#e6e3dc', hint: 'Found in B, not compared with A yet' },
  },
  /** an analysis, a scan or a test run */
  run: {
    QUEUED: { label: 'Queued', tone: 'pr', icon: 'wait' },
    RUNNING: { label: 'Running', tone: 'pr', icon: 'progress', spin: true },
    COMPLETED: { label: 'Done', tone: 'ok', icon: 'check' },
    PASSED: { label: 'Passed', tone: 'ok', icon: 'check' },
    FAILED: { label: 'Failed', tone: 'bad', icon: 'cross' },
    ERROR: { label: 'Execution error', tone: 'wa', icon: 'alert' },
  },
  /** whether a feature has a test that passes on the analysed commit (Verification) */
  test: {
    PASSED: { label: 'passed', tone: 'ok', icon: 'check', color: '#1f9d55' },
    FAILED: { label: 'failed', tone: 'bad', icon: 'cross', color: '#d6453d' },
    NOT_RUN: { label: 'not run yet', tone: 'neu', icon: 'dash', color: '#e5e2db' },
  },
  /** a step of the assessment workflow */
  step: {
    NOT_STARTED: { label: 'Not started', tone: 'neu', icon: 'dash' },
    IN_PROGRESS: { label: 'In progress', tone: 'pr', icon: 'progress', spin: true },
    COMPLETED: { label: 'Done', tone: 'ok', icon: 'check' },
    NEEDS_REVIEW: { label: 'Needs review', tone: 'pr', icon: 'neq' },
    BLOCKED: { label: 'Blocked', tone: 'wa', icon: 'alert' },
    FAILED: { label: 'Failed', tone: 'bad', icon: 'cross' },
    SKIPPED: { label: 'Skipped', tone: 'neu', icon: 'dash' },
  },
  /** how much of one layer of a feature (API, data, tests…) A has */
  coverage: {
    FULL: { label: 'Covered', tone: 'ok', icon: 'check', color: '#1f9d55' },
    PARTIAL: { label: 'Partly covered', tone: 'wa', icon: 'half', color: '#e0a100', hatch: true },
    NONE: { label: 'Not in A yet', tone: 'bad', icon: 'empty', color: '#d6453d' },
    NOT_APPLICABLE: { label: 'Not applicable', tone: 'neu', icon: 'dash' },
  },
  /** a readiness criterion */
  criterion: {
    MET: { label: 'Met', tone: 'ok', icon: 'check', color: '#1f9d55' },
    NOT_MET: { label: 'Not met', tone: 'bad', icon: 'cross', color: '#d6453d' },
    UNKNOWN: { label: 'Not known', tone: 'neu', icon: 'wait', color: '#e5e2db' },
  },
  /** the readiness of the whole migration */
  verdict: {
    READY: { label: 'Ready', tone: 'ok', icon: 'check', hint: 'Every criterion is met on the latest analysis.' },
    NOT_READY: { label: 'Not ready', tone: 'bad', icon: 'cross', hint: 'A cannot replace B yet: at least one criterion is not met.' },
    UNDETERMINED: { label: 'Undetermined', tone: 'wa', icon: 'wait', hint: 'Nothing fails, but some criteria are still unknown.' },
  },
  /** can one feature move to the target (derived by the server; the colour is the one of its bar on the exit plan) */
  featureVerdict: {
    READY: { label: 'Can leave B', tone: 'ok', icon: 'check', color: '#1f9d55', hint: 'A does the same, a person confirmed the finding and nothing is open' },
    NEEDS_WORK: { label: 'Needs work', tone: 'wa', icon: 'half', color: '#e0a100', hatch: true, hint: 'Something is missing, or it waits for an answer' },
    BLOCKED: { label: 'Blocked', tone: 'bad', icon: 'alert', color: '#d6453d', hint: 'A person recorded that the work cannot go on' },
    UNKNOWN: { label: 'Not known', tone: 'neu', icon: 'search', color: '#e6e3dc', hint: 'Too little is known to say. This is an answer, not an error' },
    OUT_OF_SCOPE: { label: 'Out of scope', tone: 'neu', icon: 'ban', color: '#bdb8ae', hint: 'Left out on purpose, with a reason' },
  },
  /** does a feature stop the source application from being switched off */
  sunsetBlocker: {
    YES: { label: 'Blocks switch-off', tone: 'bad', icon: 'alert', hint: 'The source application cannot be switched off until this is done' },
    NO: { label: 'Does not block it', tone: 'ok', icon: 'check', hint: 'The source application can be switched off without it' },
    UNKNOWN: { label: 'Not answered', tone: 'wa', icon: 'wait', hint: 'Nobody has said yet; until then it counts as a threat to the deadline' },
  },
  /** how sure we are who owns a feature */
  ownerCertainty: {
    CONFIRMED: { label: 'Owner confirmed', tone: 'ok', icon: 'check' },
    PROBABLE: { label: 'Owner probable', tone: 'wa', icon: 'wait', hint: 'A guess, for example "Sparks?" in a table' },
    UNKNOWN: { label: 'No owner named', tone: 'neu', icon: 'dash' },
  },
  /** how sure the person who declared something was */
  certainty: {
    STATED: { label: 'Stated', tone: 'ok', icon: 'check', hint: 'Somebody who knows said so' },
    ASSUMED: { label: 'Assumed', tone: 'wa', icon: 'wait', hint: 'A reasonable guess' },
    UNVERIFIED: { label: 'Unverified', tone: 'neu', icon: 'dash', hint: 'A lead nobody has checked: shown, and it holds nothing back' },
  },
  /** what a feature waits for that a person declared */
  prerequisite: {
    OPEN: { label: 'Open', tone: 'wa', icon: 'wait' },
    DONE: { label: 'Done', tone: 'ok', icon: 'check' },
    DROPPED: { label: 'Dropped', tone: 'neu', icon: 'dash' },
  },
  /** a question put to a person or team */
  question: {
    OPEN: { label: 'Open', tone: 'wa', icon: 'wait' },
    ANSWERED: { label: 'Answered', tone: 'ok', icon: 'check' },
    DROPPED: { label: 'Dropped', tone: 'neu', icon: 'dash' },
  },
  /** how bad a gap is */
  severity: {
    CRITICAL: { label: 'Critical', tone: 'bad', icon: 'alert', color: '#a8231c' },
    HIGH: { label: 'High', tone: 'bad', icon: 'gaps', color: '#e0703a' },
    MEDIUM: { label: 'Medium', tone: 'wa', icon: 'gaps', color: '#e9b949' },
    LOW: { label: 'Low', tone: 'neu', icon: 'dash', color: '#bdb8ae' },
  },
  /** where a gap is */
  gap: {
    OPEN: { label: 'Open', tone: 'neu', icon: 'dash' },
    IN_PROGRESS: { label: 'In progress', tone: 'pr', icon: 'progress' },
    RESOLVED: { label: 'Resolved', tone: 'ok', icon: 'check' },
    ACCEPTED: { label: TERMS.intentionalDifference, tone: 'neu', icon: 'dash' },
  },
  /** a task of the migration backlog */
  rec: {
    PROPOSED: { label: 'Proposed', tone: 'neu', icon: 'dash' },
    APPROVED: { label: 'Approved', tone: 'ok', icon: 'check' },
    IN_PROGRESS: { label: 'In progress', tone: 'pr', icon: 'progress' },
    DONE: { label: 'Done', tone: 'ok', icon: 'checkDouble' },
    REJECTED: { label: 'Rejected', tone: 'bad', icon: 'cross' },
  },
  /** the review of a mapping */
  /** how far a line "this feature of B is that feature of A" can be trusted */
  edge: {
    CONFIRMED: { label: 'Confirmed', tone: 'ok', icon: 'check', hint: 'A person decided on this mapping.' },
    INFERRED: { label: 'Inferred', tone: 'neu', icon: 'dash', hint: 'The tool proposes it; nobody has decided and nothing argues with it.' },
    CONFLICTING: { label: 'Conflicting', tone: 'bad', icon: 'alert', hint: 'Rejected, sent back because its targets changed, or the code shows heavy differences.' },
  },
  review: {
    PENDING: { label: 'To confirm', tone: 'wa', icon: 'wait' },
    ACCEPTED: { label: 'Accepted', tone: 'ok', icon: 'check' },
    REJECTED: { label: 'Rejected', tone: 'bad', icon: 'cross' },
    DIFFERENT_BY_DESIGN: { label: TERMS.intentionalDifference, tone: 'neu', icon: 'ban' },
    NEEDS_REVIEW: { label: 'Needs analysis', tone: 'wa', icon: 'wait' },
    NOT_REQUIRED: { label: 'No review needed', tone: 'neu', icon: 'dash' },
  },
  /** what the tool proposes about a requirement */
  outcome: {
    EQUIVALENT: { label: 'Equivalent', tone: 'ok', icon: 'check' },
    EQUIVALENT_WITH_APPROVED_DEVIATIONS: { label: 'Equivalent with approved deviations', tone: 'ok', icon: 'check' },
    PARTIAL: { label: 'Partial', tone: 'pr', icon: 'progress' },
    NOT_EQUIVALENT: { label: 'Not equivalent', tone: 'bad', icon: 'cross' },
    UNDETERMINED: { label: 'Undetermined', tone: 'wa', icon: 'wait' },
  },
  /** where a migration requirement is in its life */
  requirement: {
    DRAFT: { label: 'Draft (proposal)', tone: 'neu', icon: 'dash' },
    APPROVED: { label: 'Approved', tone: 'ok', icon: 'check' },
    SATISFIED: { label: 'Satisfied', tone: 'ok', icon: 'checkDouble' },
    NEEDS_REVIEW: { label: 'Needs review', tone: 'wa', icon: 'wait' },
    WITHDRAWN: { label: 'Withdrawn', tone: 'neu', icon: 'dash' },
    CLOSED: { label: 'Closed', tone: 'neu', icon: 'check' },
  },
  /** how far the target meets a requirement (derived, never set by hand) */
  requirementStatus: {
    IDENTIFIED: { label: 'Not required yet', tone: 'neu', icon: 'dash' },
    REQUIRED: { label: 'Required', tone: 'neu', icon: 'dash' },
    IN_PROGRESS: { label: 'In progress', tone: 'pr', icon: 'progress' },
    IMPLEMENTED: { label: 'Implemented', tone: 'ok', icon: 'check' },
    VERIFIED: { label: 'Verified', tone: 'ok', icon: 'checkDouble' },
    ACCEPTED: { label: 'Accepted', tone: 'ok', icon: 'check' },
    BLOCKED: { label: 'Blocked', tone: 'bad', icon: 'alert' },
  },
  /** a decision a person took (on a mapping or a requirement), as a state on the timeline */
  decision: {
    ACCEPT_MAPPING: { label: 'Mapping accepted', tone: 'ok', icon: 'check' },
    REJECT_MAPPING: { label: 'Mapping rejected', tone: 'bad', icon: 'cross' },
    DIFFERENT_BY_DESIGN: { label: TERMS.intentionalDifference, tone: 'neu', icon: 'ban' },
    NEEDS_REVIEW: { label: 'Sent back for analysis', tone: 'wa', icon: 'wait' },
    APPROVE_REQUIREMENT: { label: 'Requirement approved', tone: 'ok', icon: 'check' },
    WITHDRAW_REQUIREMENT: { label: 'Requirement withdrawn', tone: 'neu', icon: 'dash' },
    ACCEPT_ASSESSMENT: { label: 'Assessment accepted', tone: 'ok', icon: 'checkDouble' },
    ACCEPT_DEVIATION: { label: 'Deviation accepted', tone: 'ok', icon: 'check' },
    RETIRE_BY_DESIGN: { label: TERMS.intentionalDifference, tone: 'neu', icon: 'ban' },
    BLOCK: { label: 'Requirement blocked', tone: 'bad', icon: 'alert' },
    UNBLOCK: { label: 'Requirement unblocked', tone: 'neu', icon: 'dash' },
    REOPEN: { label: 'Requirement reopened', tone: 'wa', icon: 'wait' },
    MARK_OUT_OF_SCOPE: { label: 'Left out of scope', tone: 'neu', icon: 'dash' },
    MARK_IN_SCOPE: { label: 'Back in scope', tone: 'neu', icon: 'dash' },
    SET_SUNSET_BLOCKER: { label: 'Sunset blocker answered', tone: 'neu', icon: 'check' },
    SET_OWNER: { label: 'Owner set', tone: 'neu', icon: 'check' },
    QUESTION_ASKED: { label: 'Question asked', tone: 'wa', icon: 'wait' },
    QUESTION_ANSWERED: { label: 'Question answered', tone: 'ok', icon: 'check' },
    QUESTION_DROPPED: { label: 'Question dropped', tone: 'neu', icon: 'dash' },
    ASSESSMENT_RECORDED: { label: 'Assessment recorded by a person', tone: 'ok', icon: 'check' },
    VARIANT_ADDED: { label: 'Variant added', tone: 'neu', icon: 'dash' },
    VARIANT_ASSESSED: { label: 'Variant judged by a person', tone: 'ok', icon: 'check' },
    VARIANT_REMOVED: { label: 'Variant removed', tone: 'neu', icon: 'dash' },
    FEATURE_EDITED: { label: 'Feature corrected', tone: 'neu', icon: 'check' },
    USAGE_RECORDED: { label: 'Usage of the feature recorded', tone: 'neu', icon: 'check' },
    USER_ADDED: { label: 'Users of the feature added', tone: 'neu', icon: 'check' },
    USER_CHANGED: { label: 'Users of the feature changed', tone: 'neu', icon: 'check' },
    USER_REMOVED: { label: 'Users of the feature removed', tone: 'neu', icon: 'dash' },
    PREREQUISITE_ADDED: { label: 'Prerequisite added', tone: 'wa', icon: 'wait' },
    PREREQUISITE_DONE: { label: 'Prerequisite done', tone: 'ok', icon: 'check' },
    PREREQUISITE_DROPPED: { label: 'Prerequisite dropped', tone: 'neu', icon: 'dash' },
  },
  /** why something is in the decision queue */
  queue: {
    changed: { label: 'Changed since accepted', tone: 'wa', icon: 'alert' },
    gone: { label: 'No longer matching', tone: 'wa', icon: 'alert' },
    mapping: { label: 'Pair to check', tone: 'wa', icon: 'wait' },
    approve: { label: 'Finding to confirm', tone: 'neu', icon: 'dash' },
    accept: { label: 'Assessment to confirm', tone: 'neu', icon: 'dash' },
    blocked: { label: 'Blocked', tone: 'bad', icon: 'alert' },
    question: { label: 'Open question', tone: 'wa', icon: 'wait' },
  },
  /** the priority of a backlog task */
  priority: {
    P1: { label: 'P1', tone: 'bad', icon: 'alert' },
    P2: { label: 'P2', tone: 'wa', icon: 'gaps' },
    P3: { label: 'P3', tone: 'neu', icon: 'dash' },
  },
  /** the kind of an event on the Timeline ("ai" is the accent colour there, also for a person's decision) */
  event: {
    analysis: { label: 'Analysis', tone: 'pr', icon: 'play' },
    decision: { label: 'Decision', tone: 'ai', icon: 'check' },
    attestation: { label: 'Readiness', tone: 'ok', icon: 'flag' },
    change: { label: 'Code change', tone: 'wa', icon: 'repo' },
  },
  /** a row of the reference list, found in the code or not */
  reference: {
    FOUND: { label: 'Found', tone: 'ok', icon: 'check' },
    NOT_FOUND: { label: 'Missing', tone: 'bad', icon: 'empty' },
    MISSING: { label: 'Missing', tone: 'bad', icon: 'empty' },
  },
  /** what the tool does with a thing (Apps & repositories): reads it or never does, and what closing removes or keeps */
  reach: {
    READ: { label: 'Read', tone: 'ok', icon: 'check' },
    NEVER_READ: { label: 'Never read', tone: 'neu', icon: 'ban' },
    REMOVED: { label: 'Removed', tone: 'bad', icon: 'cross' },
    STAYS: { label: 'Stays', tone: 'ok', icon: 'check' },
    SWITCHED_OFF: { label: 'Switched off', tone: 'neu', icon: 'ban' },
  },
  /** a change somebody asked for (Activity): it went through, or it was refused or failed */
  audit: {
    OK: { label: 'Went through', tone: 'ok', icon: 'check' },
    REFUSED: { label: 'Refused', tone: 'bad', icon: 'cross' },
  },
} satisfies Record<string, Record<string, StateSpec>>;

export type StateKind = keyof typeof STATES;

/** The state of `value`, or a neutral one with the value as its word when the registry does not know it. */
export function stateOf(kind: StateKind, value: string): StateSpec {
  return (STATES[kind] as Record<string, StateSpec>)[value] ?? { label: value, tone: 'neu', icon: 'dash' };
}

const labelsOf = (kind: StateKind): Record<string, string> =>
  Object.fromEntries(Object.entries(STATES[kind]).map(([k, s]) => [k, (s as StateSpec).label]));

export const STATUS_LABEL = labelsOf('status');

export const STATUS_HINT: Record<string, string> = Object.fromEntries(
  Object.entries(STATES.status).map(([k, s]) => [k, s.hint]),
);

// Order used for stacked bars and legends: from done to not done.
export const STATUS_ORDER = [
  'FUNCTIONALLY_VERIFIED', 'IMPLEMENTED', 'PARTIALLY_MIGRATED', 'REQUIRES_REVIEW', 'NOT_STARTED', 'DIFFERENT_BY_DESIGN', 'IDENTIFIED',
];

export const DIMENSIONS = ['API', 'BACKEND', 'FRONTEND', 'DATA', 'INTEGRATION', 'SECURITY', 'TESTING'] as const;
/** The layers of a pair, as the columns of Features · By layer: how it is built, then what it does. */
export const LAYER_COLUMNS = ['BACKEND', 'API', 'FRONTEND', 'DATA', 'INTEGRATION', 'SECURITY', 'TESTING', 'FUNCTIONAL'] as const;
export const LAYER_SHORT: Record<string, string> = {
  BACKEND: 'Backend', API: 'API', FRONTEND: 'UI', DATA: 'Data', INTEGRATION: 'Integr.', SECURITY: 'Security', TESTING: 'Tests', FUNCTIONAL: 'Behav.',
};

export const DIMENSION_LABEL: Record<string, string> = {
  FUNCTIONAL: 'Functionality',
  BACKEND: 'Backend',
  API: 'API',
  FRONTEND: 'Frontend',
  DATA: 'Data',
  INTEGRATION: 'Integrations',
  SECURITY: 'Security',
  CONFIGURATION: 'Configuration',
  TESTING: 'Tests',
};

/** The layer of a gap, in the words of a person who does not read code ("Whole feature" when nothing is in A). */
export const LAYER_LABEL: Record<string, string> = {
  ...DIMENSION_LABEL, FUNCTIONAL: 'Whole feature', FRONTEND: 'UI', INTEGRATION: 'Integrations', TESTING: 'Tests',
};
export const SEVERITY_ORDER = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const;

/**
 * The analysis writes some texts in the words of the code (mapping, requirement, equivalent, target). They are said
 * the way the interface says them, until the analysis writes them so itself. Longer phrases come first.
 */
const PLAIN: [string, string][] = [
  ['Missing authorization', 'Missing access check'], ['No equivalent', 'No counterpart in A'],
  ['Data model differences', 'Data is kept differently'], ['API contract mismatch', 'Inputs or outputs differ'],
  ['Missing UI view', 'Missing screen'],
  ['Behavioral analysis is not available yet', 'The comparison of behaviour is not available yet'],
  ['The target looks equivalent', 'A seems to do the same'], ['The target has no equivalent', 'A has no counterpart'],
  ['approved the requirement', 'confirmed the finding'], ['The mapping has not been reviewed yet', 'The pair has not been checked yet'],
  ['proposed mapping', 'proposed pair'], ['Mapping accepted', 'Pair accepted'], ['Marked as an intentional difference', 'Marked as by design'],
  ['Every requirement is decided', 'Every finding is confirmed'], ['requirements are not accepted yet', 'findings are not confirmed by a person yet'],
  ['Functional equivalence', 'A does what B does'], ['are partial or not equivalent', 'are only partly in A or missing'],
  ['Every feature in scope is classified', 'Every feature in the plan is classified'],
  ['features in scope have a verdict, a sunset blocker answer and', 'features in the plan have a decision on leaving B, an answer on whether they block the switch-off and'],
  ['while a derived criterion is not met', 'while a criterion read from the analysis is not met'],
  ['Implemented in the target', 'Implemented in A'], ['the target application', 'A'], ['The target application', 'A'], ['The target', 'A'], ['the target', 'A'],
];
export const plain = (t: string | null | undefined) => PLAIN.reduce((x, [a, b]) => x.split(a).join(b), String(t ?? ''));
/** What a gap is, without the feature it is about (that is shown beside it): "Missing access check". */
export const gapTitle = (title: string) => plain(title.split(':')[0]);

export const COVERAGE_LABEL: Record<string, string> = {
  FULL: 'Covered',
  PARTIAL: 'Partly covered',
  NONE: 'Missing in A',
  NOT_APPLICABLE: 'Not applicable',
};

export const RELATION_LABEL: Record<string, string> = {
  ONE_TO_ONE: '1 : 1',
  ONE_TO_MANY: '1 : N',
  MANY_TO_ONE: 'N : 1',
  MANY_TO_MANY: 'N : M',
  NO_EQUIVALENT: TERMS.noEquivalent,
};

export const REVIEW_LABEL = labelsOf('review');

export const DECISION_LABEL: Record<string, string> = {
  ACCEPT_MAPPING: 'Accept',
  REJECT_MAPPING: 'Reject',
  DIFFERENT_BY_DESIGN: TERMS.markIntentional,
  NEEDS_REVIEW: 'Needs analysis',
};

/** What each decision on a pair does, in a few words: shown next to the buttons, so nobody decides blind. */
export const DECISION_EFFECT: Record<string, string> = {
  ACCEPT_MAPPING: 'the pair is right. Its open gaps go to the backlog, to be fixed in A.',
  DIFFERENT_BY_DESIGN: 'A differs on purpose. Nothing to fix; the reason is recorded.',
  REJECT_MAPPING: 'the pair is wrong. The feature then counts as missing in A.',
  NEEDS_REVIEW: 'not sure yet. The pair is analysed again.',
  APPROVE_REQUIREMENT: 'what the tool found is right. It counts for readiness.',
  ACCEPT_ASSESSMENT: 'A does what B does. The feature can count as done.',
};

export const TRANSFORMATION_LABEL: Record<string, string> = {
  DIRECT_REPLACEMENT: 'Direct replacement',
  REIMPLEMENTATION: 'Reimplementation',
  ENHANCEMENT: 'Enhancement',
  FUNCTIONAL_TRANSFORMATION: 'Functional transformation',
  RETIRED_BY_DESIGN: TERMS.intentionalDifference,
};
export const TRANSFORMATION_HINT: Record<string, string> = {
  DIRECT_REPLACEMENT: 'Same function, same behaviour',
  REIMPLEMENTATION: 'Same business capability, different implementation',
  ENHANCEMENT: 'Existing scope kept, new capabilities added',
  FUNCTIONAL_TRANSFORMATION: 'Process changed, simplified, merged or split',
  RETIRED_BY_DESIGN: 'Deliberately dropped, approved by a person',
};
export const REQUIREMENT_STATUS_LABEL = labelsOf('requirementStatus');
export const REQUIREMENT_STATE_LABEL = labelsOf('requirement');
export const OUTCOME_LABEL = labelsOf('outcome');
export const REQUIREMENT_DECISION_LABEL: Record<string, string> = {
  APPROVE_REQUIREMENT: 'Approve requirement', WITHDRAW_REQUIREMENT: 'Withdraw requirement',
  ACCEPT_ASSESSMENT: 'Accept assessment', ACCEPT_DEVIATION: 'Accept deviation', RETIRE_BY_DESIGN: TERMS.markIntentional,
  BLOCK: 'Block', UNBLOCK: 'Unblock', REOPEN: 'Reopen',
  MARK_OUT_OF_SCOPE: 'Leave out of scope', MARK_IN_SCOPE: 'Bring back into scope',
  SET_SUNSET_BLOCKER: 'Answer sunset blocker', SET_OWNER: 'Set owner',
  QUESTION_ASKED: 'Question asked', QUESTION_ANSWERED: 'Question answered', QUESTION_DROPPED: 'Question dropped',
  ASSESSMENT_RECORDED: 'Assessment recorded by a person',
  VARIANT_ADDED: 'Variant added', VARIANT_ASSESSED: 'Variant judged by a person', VARIANT_REMOVED: 'Variant removed',
  FEATURE_EDITED: 'Feature corrected',
  USAGE_RECORDED: 'Usage of the feature recorded',
  USER_ADDED: 'Users of the feature added', USER_CHANGED: 'Users of the feature changed', USER_REMOVED: 'Users of the feature removed',
  PREREQUISITE_ADDED: 'Prerequisite added', PREREQUISITE_DONE: 'Prerequisite done', PREREQUISITE_DROPPED: 'Prerequisite dropped',
};
/** The order of the verdicts in a bar and a legend: from what can move to what is not known. */
export const VERDICT_ORDER = ['READY', 'NEEDS_WORK', 'BLOCKED', 'UNKNOWN'] as const;

export const SEVERITY_LABEL = labelsOf('severity');
export const GAP_STATUS_LABEL = labelsOf('gap');
export const REC_STATUS_LABEL = labelsOf('rec');
export const RUN_STATUS_LABEL = labelsOf('run');
/** the results a test run can have (the run states without Completed) */
export const TEST_RESULT_LABEL: Record<string, string> = Object.fromEntries(
  Object.entries(RUN_STATUS_LABEL).filter(([k]) => k !== 'COMPLETED'),
);
export const AGENT_LABEL: Record<string, string> = {
  architecture_discovery: 'Architecture',
  feature_discovery: 'Feature discovery',
  semantic_mapping: 'Pairing by meaning',
  behavioral_analysis: 'Comparing behaviour',
  gap_analysis: 'Gap analysis',
  recommendation: 'Recommendations',
};

export const pct = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`);

export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString('en-US', { dateStyle: 'short', timeStyle: 'short' }) : '—';

/** A day (a deadline), without a time. Written in UTC, as the server keeps it. */
export const fmtDay = (s: string | null | undefined) =>
  s ? new Date(`${s}T00:00:00Z`).toLocaleDateString('en-US', { dateStyle: 'medium', timeZone: 'UTC' }) : '—';

export const fmtUsd =(v: number | null | undefined) => {
  if (v == null) return '—';
  if (v === 0) return '$0';
  if (v < 0.01) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(2)}`;
};

export const fmtTokens = (n: number | null | undefined) => {
  if (n == null) return '—';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
};

export const shortSha = (s: string | null | undefined) => (s ? s.replace(/^tree-/, '').slice(0, 10) : '—');

/** The steps of the analysis in plain words; the server's names stay for the engineers, in the step panel. */
export const STEP_TITLE: Record<number, string> = {
  1: 'Find the features', 2: 'Understand what they mean', 3: 'Compare what they accept', 4: 'Compare how they are built',
  5: 'Compare what users can do', 6: 'Pair B with A', 7: 'Back it with evidence and tests', 8: 'Confirm the findings',
};
export const STEP_GOAL: Record<number, string> = {
  6: 'Link every feature of B to what does the same in A: one feature, several, or none.',
  8: 'Say, for each feature, how far A covers it, and record the decision of a person.',
};
const FACT_WORDS: [string, string][] = [
  ['source features', 'features in B'], ['target features', 'features in A'], ['mappings', 'pairs'],
  ['awaiting review', 'to check'], ['requirements', 'findings'], ['draft', 'not confirmed yet'],
];
const GAP_FACT: Record<string, string> = { api: 'API', frontend: 'UI', testing: 'Test' };
/** The label of one fact of a step, in plain words and with a capital. */
export const factLabel = (label: string) => {
  const gap = label.match(/^gaps (\w+)$/);
  if (gap) return `${GAP_FACT[gap[1]] ?? gap[1].charAt(0).toUpperCase() + gap[1].slice(1)} gaps`;
  const l = FACT_WORDS.reduce((x, [a, b]) => x.split(a).join(b), label).replace(/ in ([ab])$/, (_, x: string) => ` in ${x.toUpperCase()}`);
  return l.charAt(0).toUpperCase() + l.slice(1);
};
