import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom';
import '@fontsource-variable/inter';
import './styles.css';
import { ProjectsPage } from './pages/Projects';
import { NewProjectPage } from './pages/NewProject';
import { HubLayout, ProjectLayout, WorkspaceLayout } from './pages/ProjectLayout';
import { OverviewPage } from './pages/Overview';
import { ExitPlanPage } from './pages/ExitPlan';
import { QueuePage } from './pages/Queue';
import { SetupPage } from './pages/Setup';
import { FeaturesPage } from './pages/Features';
import { MappingPage } from './pages/Mapping';
import { ComparePage } from './pages/Compare';
import { ArchitecturePage } from './pages/Architecture';
import { AssessmentPage } from './pages/Assessment';
import { ReadinessPage } from './pages/Readiness';
import { TimelinePage } from './pages/Timeline';
import { CoveragePage } from './pages/Coverage';
import { GapsPage } from './pages/Gaps';
import { RecommendationsPage } from './pages/Recommendations';
import { VerificationPage } from './pages/Verification';
import { HistoryPage } from './pages/History';
import { ActivityPage } from './pages/Activity';

/** An old address of a project page: the same page at its new address, with the same filters. */
function Moved({ to }: { to: string }) {
  const { projectId } = useParams();
  const { search } = useLocation();
  return <Navigate to={`/p/${projectId}${to ? `/${to}` : ''}${search}`} replace />;
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<WorkspaceLayout />}>
          <Route path="/" element={<ProjectsPage />} />
          <Route path="/projects/new" element={<NewProjectPage />} />
          <Route path="/activity" element={<ActivityPage />} />
        </Route>
        <Route path="/p/:projectId" element={<ProjectLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="decisions" element={<QueuePage />} />
          <Route path="setup" element={<SetupPage />} />
          <Route path="architecture" element={<ArchitecturePage />} />
          <Route path="coverage" element={<CoveragePage />} />
          <Route path="gaps" element={<GapsPage />} />
          <Route path="backlog" element={<RecommendationsPage />} />
          <Route path="verification" element={<VerificationPage />} />
          {/* screens with views: one menu item, the views under the title (no path of their own, so links in a view
              resolve from the project as before) */}
          <Route element={<HubLayout hub="features" />}>
            <Route path="features" element={<ComparePage />} />
            <Route path="features/list" element={<FeaturesPage />} />
            <Route path="features/layers" element={<MappingPage />} />
          </Route>
          <Route element={<HubLayout hub="readiness" />}>
            <Route path="readiness" element={<ReadinessPage />} />
            <Route path="readiness/exit-plan" element={<ExitPlanPage />} />
            <Route path="readiness/analysis" element={<AssessmentPage />} />
          </Route>
          <Route element={<HubLayout hub="history" />}>
            <Route path="history" element={<TimelinePage />} />
            <Route path="history/runs" element={<HistoryPage />} />
          </Route>
          {/* the addresses of the screens before they were merged, kept for links people saved */}
          <Route path="overview" element={<Moved to="" />} />
          <Route path="compare" element={<Moved to="features" />} />
          <Route path="mapping" element={<Moved to="features/layers" />} />
          <Route path="exit-plan" element={<Moved to="readiness/exit-plan" />} />
          <Route path="assessment" element={<Moved to="readiness/analysis" />} />
          <Route path="timeline" element={<Moved to="history" />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>,
);
