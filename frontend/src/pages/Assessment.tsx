import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, RerunStage, StepStatus, WorkflowStep } from '../api';
import { useAsync } from '../hooks';
import { AnalysisContext, Drawer, DrawerSection, Empty, ErrorNote, EvidenceList, Loading, PageHeader, Pill, StateKey, StatusBar, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { RunAnalysis } from './Overview';
import { Journeys } from '../components/Journeys';
import { factLabel, fmtDate, pct, plain, shortSha, STEP_GOAL, STEP_TITLE } from '../labels';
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

const stepTitle = (s: WorkflowStep) => STEP_TITLE[s.number] ?? s.title;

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
  const done = steps.filter((s) => s.status === 'COMPLETED').length;
  const dist = dashboard?.status_distribution ?? {};
  const d = data?.decision;

  return (
    <div className="page">
      <PageHeader title={pageTitle('readiness')} actions={<RunAnalysis />}
                  context={data?.analysis && <AnalysisContext analysis={data.analysis} />} />

      <ErrorNote error={wf.error} />
      {wf.loading && !data && <Loading />}
      {data && !data.analysis && <Empty icon="checkDouble" title="No analysis yet"><p>Run an analysis to start the assessment.</p></Empty>}

      {data?.analysis && d && (
        <>
          <p className="page-intro">
            {steps.length} steps from raw code to a decision a person signs. {done} {done === 1 ? 'is' : 'are'} done
            {steps.length > done && <>, {steps.length - done} wait for review</>}. A step that is done means the analysis ran, not that the result is good.
          </p>
          <ol className="step-grid">
            {steps.map((s) => (
              <li key={s.key}>
                <button type="button" className={`panel step-card${open === s.key ? ' is-selected' : ''}${s.available ? '' : ' is-off'}`}
                        aria-pressed={open === s.key} aria-haspopup="dialog" onClick={() => setOpen(s.key)}>
                  <span className="step-card-head">
                    <span className={`step-num${s.status === 'COMPLETED' ? ' is-done' : ''}`}>{s.number}</span>
                    <StepPill status={s.status} partial={s.partial} />
                  </span>
                  <strong className="step-card-title">{stepTitle(s)}</strong>
                  <span className="step-card-goal">{STEP_GOAL[s.number] ?? s.goal}</span>
                  {s.facts.length > 0 && (
                    <dl className="step-facts">
                      {s.facts.map((f) => <div key={f.label}><dt>{factLabel(f.label)}</dt><dd>{f.value}</dd></div>)}
                    </dl>
                  )}
                </button>
              </li>
            ))}
          </ol>

          <div className="found-grid">
            <section className="panel found-card" aria-labelledby="found">
              <h2 id="found">What the tool found</h2>
              <StatusBar dist={dist} size="large" label="Features of B" />
              <StateKey dist={dist} />
              <p className="small muted">Read from the code of both applications. Only a passing test or a person makes a finding certain.</p>
            </section>
            <section className="panel found-card" aria-labelledby="confirmed">
              <h2 id="confirmed">Confirmed by a person</h2>
              <p className="found-figure"><strong>{d.accepted}<span> of {d.requirements}</span></strong> findings confirmed</p>
              <p className="small muted">{d.open} still wait. A finding counts for readiness only after a person confirms it.</p>
              <div><Link className="btn primary" to={`/p/${projectId}/decisions`}>Go to decisions<Icon name="forward" size={16} /></Link></div>
            </section>
          </div>
        </>
      )}

      <StepDrawer step={step} total={steps.length} projectId={projectId}
                  analysisId={data?.analysis?.status === 'COMPLETED' || data?.analysis?.status === 'FAILED' ? data.analysis.id : undefined}
                  retryFrom={data?.analysis?.status === 'FAILED' ? data.analysis.retry_from : null}
                  busy={running} onClose={() => setOpen(null)} onRerun={() => { wf.reload(); refresh(); }} />
    </div>
  );
}

/** The stage a step restarts from: the step and everything after it runs again on the same commits. */
const RERUN_FROM: Record<string, { stage: RerunStage; text: string }> = {
  discovery: { stage: 'discovery', text: 'Runs again: finding the features, the pairing, gaps and recommendations' },
  behavioral: { stage: 'mapping', text: 'Runs again: the pairing, the comparison of behaviour, gaps and recommendations' },
  semantic: { stage: 'mapping', text: 'Runs again: the pairing, gaps and recommendations' },
  mapping: { stage: 'mapping', text: 'Runs again: the pairing, gaps and recommendations' },
  structural: { stage: 'gaps', text: 'Runs again: gaps and recommendations' },
};

/** Where a step's decisions are made. */
const STEP_LINK: Record<string, { to: string; label: string }> = {
  mapping: { to: 'features/layers?review=1', label: 'Check the pairs' },
  assessment: { to: 'decisions', label: 'Open Decisions' },
  evidence: { to: 'verification', label: 'Verification' },
};

function StepDrawer({ step, total, projectId, analysisId, retryFrom, busy, onClose, onRerun }: {
  step?: WorkflowStep; total: number; projectId: string; analysisId?: string; retryFrom: RerunStage | null; busy: boolean; onClose: () => void; onRerun: () => void;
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
  // the scope says what the step reads, then what it does not read yet
  const [reads, ...rest] = (step?.scope ?? '').split('. ');
  return (
    <Drawer open={!!step} onClose={onClose} title={step ? stepTitle(step) : 'Step'}
            subtitle={step && <>
              <StepPill status={step.status} partial={step.partial} />
              <span className="muted">Step {step.number} of {total}</span>
              {step.confidence != null && <Tag title="Average confidence of the proposed pairs">Confidence {pct(step.confidence)}</Tag>}
            </>}
            footer={step && link && <Link className="btn ghost" to={`/p/${projectId}/${link.to}`}>{link.label}<Icon name="forward" size={16} /></Link>}>
     {step && (
      <div className="stack">
      <DrawerSection title="Goal" bare><p className="lead">{STEP_GOAL[step.number] ?? step.goal}</p></DrawerSection>
      <DrawerSection title="What it reads" bare>
        <p>{reads.replace(/\.$/, '')}.</p>
        {rest.length > 0 && <p className="small muted row-icon"><Icon name="empty" size={16} />{rest.join('. ')}</p>}
        <p className="small muted">In the analysis: {step.title}</p>
      </DrawerSection>
      {!step.available && <p className="note inline">This analysis is not available yet. The step stays open and does not count as done.</p>}
      {step.facts.length > 0 && (
        <div className="fact-tiles is-figures">
          {step.facts.map((f) => <div key={f.label}><strong>{f.value}</strong><span>{factLabel(f.label)}</span></div>)}
        </div>
      )}
      {step.issues.length > 0 && step.available && (
        <DrawerSection title="Issues and differences" bare>
          <ul className="small">{step.issues.map((i, n) => <li key={n}>{plain(i)}</li>)}</ul>
        </DrawerSection>
      )}
      {step.decisions_required.length > 0 && (
        <DrawerSection title="Decisions needed from a person" bare>
          <ul className="small">{step.decisions_required.map((i, n) => <li key={n}>{plain(i)}</li>)}</ul>
        </DrawerSection>
      )}
      {step.key === 'journey' && step.status !== 'NOT_STARTED' && (
        <DrawerSection title="What a user reaches" bare>
          <Journeys projectId={projectId} />
        </DrawerSection>
      )}
      {rerun && analysisId && (
        <div className="soft-box">
          <h3>{stopped ? `Start again from ${retryFrom}` : 'Run again from this step'}</h3>
          <p className="small muted">{rerun.text}. The same commits are used, so only the analysis changes, not the code. The earlier run stays in the history.</p>
          <div>
            <button className="btn" disabled={busy || starting} onClick={start}>
              <Icon name="play" size={16} />{stopped ? `Start again from ${retryFrom}` : 'Run again from this step'}
            </button>
          </div>
          <ErrorNote error={error} />
        </div>
      )}
      {step.history.length > 0 && (
        <DrawerSection title={`Earlier runs · ${step.history.length}`} bare>
          <ul className="run-list">
            {step.history.map((h, i) => (
              <li key={h.analysis_id}>
                <StepPill status={h.status} />
                <span className="nowrap">{fmtDate(h.finished_at)}</span>
                <code className="ellipsis">B {shortSha(h.source_commits[0])} → A {shortSha(h.target_commits[0])}</code>
                <span className="small muted">{[i === 0 && 'latest', h.reused && `taken over${h.from_stage ? ` (run again from ${h.from_stage})` : ''}`].filter(Boolean).join(' · ')}</span>
              </li>
            ))}
          </ul>
        </DrawerSection>
      )}
      {step.evidence.length > 0 && step.available && (
        <details className="fold-box">
          <summary>For the people who know the code</summary>
          <p className="small muted">A few of the places this result stands on.</p>
          <EvidenceList items={step.evidence.map((e) => ({ ...e, symbol: e.feature ? `${e.feature}${e.symbol ? `: ${e.symbol}` : ''}` : e.symbol }))} />
        </details>
      )}
      </div>
     )}
    </Drawer>
  );
}
