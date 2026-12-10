import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import './styles.css';
import { ProjectsPage } from './pages/Projects';
import { NewProjectPage } from './pages/NewProject';
import { ProjectLayout } from './pages/ProjectLayout';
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

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/projects/new" element={<NewProjectPage />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/p/:projectId" element={<ProjectLayout />}>
          <Route index element={<QueuePage />} />
          <Route path="overview" element={<OverviewPage />} />
          <Route path="exit-plan" element={<ExitPlanPage />} />
          <Route path="setup" element={<SetupPage />} />
          <Route path="features" element={<FeaturesPage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="architecture" element={<ArchitecturePage />} />
          <Route path="assessment" element={<AssessmentPage />} />
          <Route path="readiness" element={<ReadinessPage />} />
          <Route path="timeline" element={<TimelinePage />} />
          <Route path="coverage" element={<CoveragePage />} />
          <Route path="mapping" element={<MappingPage />} />
          <Route path="gaps" element={<GapsPage />} />
          <Route path="backlog" element={<RecommendationsPage />} />
          <Route path="verification" element={<VerificationPage />} />
          <Route path="history" element={<HistoryPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>,
);
