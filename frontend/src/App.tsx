import React from "react";
import { Modals } from "./components/layout/Modals";
import { Sidebar } from "./components/layout/Sidebar";
import { TopHeader } from "./components/layout/TopHeader";
import { StudioProvider, useStudio } from "./context/StudioContext";
import { ActivitiesPage } from "./pages/ActivitiesPage";
import { AnalyzerPage } from "./pages/AnalyzerPage";
import { DashboardPage } from "./pages/DashboardPage";
import { InstantVideoPage } from "./pages/InstantVideoPage";
import { MyDataPage } from "./pages/MyDataPage";
import { PipelinePage } from "./pages/PipelinePage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TemplatesPage } from "./pages/TemplatesPage";
import { ToolsPage } from "./pages/ToolsPage";
import { CriticFixerPanel } from "./pages/studio/CriticFixerPanel";
import { LiveDubbingPanel } from "./pages/studio/LiveDubbingPanel";
import { PodcastFirstPanel } from "./pages/studio/PodcastFirstPanel";
import { PublishPackPanel } from "./pages/studio/PublishPackPanel";
import { RenderStudioPanel } from "./pages/studio/RenderStudioPanel";
import { ResearchGapsPanel } from "./pages/studio/ResearchGapsPanel";
import { ScriptPromptsPanel } from "./pages/studio/ScriptPromptsPanel";
import { RetentionPanel, SeoSuggestPanel, ThumbnailsPanel } from "./pages/studio/SeoThumbsRetentionPanels";
import { StudioSpineShell } from "./pages/studio/StudioSpineShell";
import { VoiceoverPanel } from "./pages/studio/VoiceoverPanel";

const StudioRouter: React.FC = () => {
  const { currentView } = useStudio();

  const renderActiveView = () => {
    switch (currentView) {
      case "dashboard":
        return <DashboardPage />;
      case "simple":
        return <InstantVideoPage />;
      case "jobs":
        return <PipelinePage />;
      case "tools":
        return <ToolsPage />;
      case "analyzer":
        return <AnalyzerPage />;
      case "templates":
        return <TemplatesPage />;
      case "projects":
        return <ProjectsPage />;
      case "mydata":
        return <MyDataPage />;
      case "activities":
        return <ActivitiesPage />;
      case "settings":
        return <SettingsPage />;
      case "1":
        return <ResearchGapsPanel />;
      case "podcast":
        return <PodcastFirstPanel />;
      case "3":
      case "create":
        return <ScriptPromptsPanel />;
      case "5":
        return <VoiceoverPanel />;
      case "6":
        return <RenderStudioPanel />;
      case "dub":
        return <LiveDubbingPanel />;
      case "7":
        return <CriticFixerPanel />;
      case "8":
        return <PublishPackPanel />;
      case "seo":
        return <SeoSuggestPanel />;
      case "thumbs":
        return <ThumbnailsPanel />;
      case "retention":
        return <RetentionPanel />;
      default:
        return <DashboardPage />;
    }
  };

  return (
    <div className="min-h-screen flex bg-[#f8fafc] text-slate-900 dark:bg-[#07080c] dark:text-zinc-100 w-full transition-colors duration-200">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <TopHeader />
        <main className="flex-1 p-4 sm:p-6">
          <StudioSpineShell>{renderActiveView()}</StudioSpineShell>
        </main>
      </div>
      <Modals />
    </div>
  );
};

export const App: React.FC = () => (
  <StudioProvider>
    <StudioRouter />
  </StudioProvider>
);

export default App;
