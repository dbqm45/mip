import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, RerunStage, StepStatus, WorkflowStep } from '../api';
import { useAsync } from '../hooks';
import { AnalysisContext, Drawer, DrawerSection, Empty, ErrorNote, EvidenceList, Loading, PageHeader, Pill, Section, StatCard, StatGroup, Tag } from '../components/ui';
import { Journeys } from '../components/Journeys';
import { fmtDate, pct, shortSha, stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * Functional Equivalence Assessment Workflow. Three things are shown apart on purpose:
 * the progress of the analysis, what it found, and what people have decided.
 * A COMPLETED step means the analysis ran, not that the result is good.
 */

const StepPill = ({ status, partial }: { status: StepStatus; partial?: boolean }) => (
  <Pill kind="step" value={status} label={partial ? 'Done, run not whole' : undefined}
        title={partial ? 'This step finished, but the analysis stopped after it. Start the analysis again to complete the rest.' : undefined} />
);

export function AssessmentPage() {
  const { projectId, dashboard, refresh } = useProject();
  const running = !!dashboard?.running_analysis;
  const wf = useAsync(() => api.assessmentWorkflow(projectId), [projectId, dashboard?.latest_analysis?.id], running ? 3000 : false);
  const steps = wf.data?.steps ?? [];
  const [params, setParams] = useSearchParams();
  const open = params.get('open');
  const setOpen = (key: string | null) => {
    const n = new URLSearchParams(params);
    if (key) n.set('open', key); else n.delete('open');
    setParams(n, { replace: true });
  };
  const step = steps.find((s) => s.key === open);
  const data = wf.data;

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('readiness')}
        subtitle="Does the target application take over what the source does? The steps show how far the analysis has got. A completed step means the analysis ran, not that the result is good."
        context={data?.analysis && <AnalysisContext analysis={data.analysis} />}
      />

      <ErrorNote error={wf.error} />
      {wf.loading && !data && <Loading />}
      {data && !data.analysis && <Empty icon="checkDouble" title="No analysis yet"><p>Run an analysis on the Overview page to start the assessment.</p></Empty>}

      {data?.analysis && (
        <>
          <Section title="Workflow" hint="progress of the analysis">
            <ol className="wf-steps">
              {steps.map((s) => (
                <li key={s.key}>
                  <button className={`wf-step sel-card${open === s.key ? ' is-selected' : ''}${s.available ? '' : ' is-off'}`} aria-pressed={open === s.key}
                          aria-haspopup="dialog" onClick={() => setOpen(s.key)}>
                    <span className="wf-num">{s.number}</span>
                    <span className="wf-title">{s.title}</span>
                    <StepPill status={s.status} partial={s.partial} />
                  </button>
                </li>
              ))}
            </ol>
          </Section>

          <div className="wf-two">
            <Section title="Results" hint="what the analysis found">
              {Object.keys(data.results.outcomes).length === 0 && <p className="muted small">No assessments yet.</p>}
              {Object.keys(data.results.outcomes).length > 0 && (
                <StatGroup label="Requirements by assessment outcome">
                  {Object.entries(data.results.outcomes).map(([o, n]) => (
                    <StatCard key={o} value={n} label={stateOf('outcome', o).label} tone={stateOf('outcome', o).tone} />
                  ))}
                </StatGroup>
              )}
              {data.results.differences.length > 0 && (
                <>
                  <h4>Differences found</h4>
                  <ul className="small wf-list">
                    {data.results.differences.map((d) => (
                      <li key={`${d.requirement_id}-${d.gap_id}`}><Tag>{d.category}</Tag> <strong>{d.feature}</strong>: {d.title}</li>
                    ))}
                  </ul>
                </>
              )}
            </Section>

            <Section title="Decision" hint="what people have decided">
              <p><strong>{data.decision.accepted} of {data.decision.requirements}</strong> requirements accepted &middot; <strong>{data.decision.open}</strong> still open</p>
              <div className="meter" role="img" aria-label={`${data.decision.accepted} of ${data.decision.requirements} accepted`}>
                <span style={{ width: pct(data.decision.requirements ? data.decision.accepted / data.decision.requirements : 0) }} />
              </div>
              <ul className="wf-outcomes">
                {Object.entries(data.decision.states).map(([s, n]) => (
                  <li key={s}><Pill kind="requirement" value={s} /> <strong>{n}</strong></li>
                ))}
              </ul>
              <p className="small muted">Requirements are approved and assessments accepted on the Decisions page.</p>
              <div><Link className="btn ghost small" to={`/p/${projectId}/decisions`}>Open Decisions &rsaquo;</Link></div>
            </Section>
          </div>
        </>
      )}

      <StepDrawer step={step} projectId={projectId} analysisId={data?.analysis?.status === 'COMPLETED' || data?.analysis?.status === 'FAILED' ? data.analysis.id : undefined}
                  retryFrom={data?.analysis?.status === 'FAILED' ? data.analysis.retry_from : null}
                  busy={running} onClose={() => setOpen(null)} onRerun={() => { wf.reload(); refresh(); }} />
    </div>
  );
}

/** The stage a step restarts from: the step and everything after it runs again on the same commits. */
const RERUN_FROM: Record<string, { stage: RerunStage; text: string }> = {
  discovery: { stage: 'discovery', text: 'Runs again: feature discovery, mapping, gaps and recommendations' },
  behavioral: { stage: 'mapping', text: 'Runs again: mapping, behavioral analysis, gaps and recommendations' },
  semantic: { stage: 'mapping', text: 'Runs again: mapping, gaps and recommendations' },
  mapping: { stage: 'mapping', text: 'Runs again: mapping, gaps and recommendations' },
  structural: { stage: 'gaps', text: 'Runs again: gap analysis and recommendations' },
};

/** One step of the workflow: what it is for, what it found, what it needs from a person, and its earlier runs. */
/** Where a step's decisions are made. */
const STEP_LINK: Record<string, { to: string; label: string }> = {
  mapping: { to: 'features/layers?review=1', label: 'Check the pairs' },
  assessment: { to: 'decisions', label: 'Open Decisions' },
  evidence: { to: 'verification', label: 'Verification' },
};

function StepDrawer({ step, projectId, analysisId, retryFrom, busy, onClose, onRerun }: {
  step?: WorkflowStep; projectId: string; analysisId?: string; retryFrom: RerunStage | null; busy: boolean; onClose: () => void; onRerun: () => void;
}) {
  const [error, setError] = useState<Error>();
  const [starting, setStarting] = useState(false);
  // An analysis that stopped is started again from the stage it stopped in, whichever step is open: the stages before it are kept.
  const stopped = analysisId !== undefined && retryFrom !== null;
  const rerun = stopped ? { stage: retryFrom, text: `Starts again from ${retryFrom}; what was done before it is taken over` }
    : step && RERUN_FROM[step.key];
  const link = step && STEP_LINK[step.key];
  const start = async () => {
    if (!analysisId || !rerun) return;
    setStarting(true);
    try { await api.rerun(analysisId, rerun.stage); setError(undefined); onRerun(); } catch (e) { setError(e as Error); } finally { setStarting(false); }
  };
  return (
    <Drawer open={!!step} onClose={onClose} title={step ? `${step.number}. ${step.title}` : 'Step'}
            subtitle={step && <>
              <StepPill status={step.status} partial={step.partial} />
              {step.confidence != null && <Tag title="Average confidence of the proposed mappings">Confidence {pct(step.confidence)}</Tag>}
            </>}
            footer={step && <>
              {link && <Link className="btn ghost" to={`/p/${projectId}/${link.to}`}>{link.label} &rsaquo;</Link>}
              {rerun && analysisId && (
                <button className="btn" disabled={busy || starting} onClick={start}
                        title="Earlier results are kept. The same commits are used, so only the analysis changes, not the code.">
                  {stopped ? `Start again from ${retryFrom}` : 'Run again from this step'}
                </button>
              )}
            </>}>
     {step && (
      <div className="stack">
      <p><strong>Goal.</strong> {step.goal}</p>
      <p className="small muted"><strong>Scope.</strong> {step.scope}</p>
      {!step.available && <p className="note inline">This analysis is not available yet. The step stays open and does not count as done.</p>}
      {step.facts.length > 0 && (
        <StatGroup label="Facts of this step">
          {step.facts.map((f) => <StatCard key={f.label} value={f.value} label={f.label} />)}
        </StatGroup>
      )}
      {step.issues.length > 0 && step.available && (
        <DrawerSection title="Issues and differences" icon="gaps">
          <ul className="small">{step.issues.map((i, n) => <li key={n}>{i}</li>)}</ul>
        </DrawerSection>
      )}
      {step.key === 'journey' && step.status !== 'NOT_STARTED' && (
        <DrawerSection title="What a user reaches" icon="compare">
          <Journeys projectId={projectId} />
        </DrawerSection>
      )}
      {step.evidence.length > 0 && step.available && (
        <DrawerSection title="Evidence" icon="search">
          <p className="small muted">A few of the places this result stands on.</p>
          <EvidenceList items={step.evidence.map((e) => ({ ...e, symbol: e.feature ? `${e.feature}${e.symbol ? `: ${e.symbol}` : ''}` : e.symbol }))} />
        </DrawerSection>
      )}
      {step.decisions_required.length > 0 && (
        <DrawerSection title="Decisions needed from a person" icon="wait">
          <ul className="small">{step.decisions_required.map((i, n) => <li key={n}>{i}</li>)}</ul>
        </DrawerSection>
      )}
      {rerun && analysisId && <p className="small muted">Run again from this step: {rerun.text}. The earlier run stays in the history.</p>}
      <ErrorNote error={error} />
      {step.history.length > 0 && (
        <DrawerSection title={`Earlier runs (${step.history.length})`} icon="history">
          <ul className="small wf-list">
            {step.history.map((h, i) => (
              <li key={h.analysis_id}>
                <StepPill status={h.status} /> {fmtDate(h.finished_at)} · B {shortSha(h.source_commits[0])} → A {shortSha(h.target_commits[0])}
                {i === 0 && <span className="muted"> · latest</span>}
                {h.reused && <span className="muted"> · taken over{h.from_stage ? ` (run again from ${h.from_stage})` : ''}</span>}
              </li>
            ))}
          </ul>
        </DrawerSection>
      )}
      </div>
     )}
    </Drawer>
  );
}
