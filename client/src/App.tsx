import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAssistantSocket } from './hooks/useAssistantSocket';
import { useDocumentContext } from './hooks/useDocumentContext';
import { useSystemMetrics } from './hooks/useSystemMetrics';
import {
  AssistantState,
  ModuleId,
  NavView,
  ReminderHistoryItem,
} from './types/assistant';
import { TopTelemetryBar } from './components/TopTelemetryBar';
import { NavRail } from './components/NavRail';
import { NeuralHubStage } from './components/NeuralHubStage';
import { ToolsPanel } from './components/ToolsPanel';
import { FileDropzone } from './components/FileDropzone';
import { ActivityPanel } from './components/ActivityPanel';
import { TranscriptDock } from './components/TranscriptDock';
import { Mic, MicOff, Square } from 'lucide-react';

const mapToolToModule = (tool: string): ModuleId | null => {
  switch (tool) {
    case 'analyze_screen':
      return 'vision';
    case 'web_search':
      return 'search';
    case 'set_volume':
    case 'mute_volume':
    case 'lock_screen':
    case 'take_screenshot':
    case 'launch_app':
      return 'os';
    case 'create_reminder':
    case 'list_reminders':
    case 'get_battery':
    case 'get_battery_status':
    case 'system_status':
    case 'get_system_metrics':
    case 'get_cpu':
    case 'get_cpu_status':
    case 'get_ram':
    case 'get_ram_status':
    case 'send_toast':
    case 'notify':
      return 'health';
    default:
      return null;
  }
};

const VIEW_LABELS: Record<Exclude<NavView, 'hub'>, string> = {
  tools: 'OS AUTOMATION TOOLS',
  docs: 'DOCUMENT CONTEXT',
  activity: 'ACTIVITY & ALERTS',
};

const getCompactStateDot = (state: AssistantState) => {
  switch (state) {
    case 'LISTENING':
      return 'bg-accent-listening animate-pulse';
    case 'THINKING':
      return 'bg-accent-thinking animate-pulse';
    case 'SPEAKING':
      return 'bg-accent-speaking animate-pulse';
    case 'IDLE':
    default:
      return 'bg-neural-cyan';
  }
};

export const App: React.FC = () => {
  const {
    connectionStatus,
    assistantState,
    transcripts,
    toolExecutions,
    reminderAlerts,
    startListening,
    stopListening,
    sendTextCommand,
    stopSpeaking,
    sendDirectTool,
    dismissAlert,
    clearTranscripts,
  } = useAssistantSocket();

  const { metrics } = useSystemMetrics();
  const {
    activeContext,
    isUploading,
    statusMessage,
    uploadFile,
    clearContext,
    dismissStatus,
  } = useDocumentContext();

  const [activeView, setActiveView] = useState<NavView>('hub');
  const [inputCommand, setInputCommand] = useState('');
  const [alertHistory, setAlertHistory] = useState<ReminderHistoryItem[]>([]);
  const [activeModulePulse, setActiveModulePulse] = useState<{
    id: ModuleId;
    status: 'success' | 'error';
  } | null>(null);

  const commandInputRef = useRef<HTMLInputElement>(null);
  const lastSeenToolIdRef = useRef<string | null>(null);

  // Sync incoming reminder alerts into session history so dismissed alerts stay visible in Activity
  useEffect(() => {
    if (reminderAlerts.length === 0) return;
    setAlertHistory((prev) => {
      const seen = new Set(prev.map((item) => `${item.id}-${item.timestamp}`));
      const additions = reminderAlerts
        .filter((alert) => !seen.has(`${alert.id}-${alert.timestamp}`))
        .map((alert) => ({ ...alert, dismissed: false }));
      return additions.length > 0 ? [...prev, ...additions] : prev;
    });
  }, [reminderAlerts]);

  // Pulse matching Hub module card for 6s after each new tool execution
  useEffect(() => {
    if (toolExecutions.length === 0) return;
    const latest = toolExecutions[toolExecutions.length - 1];
    if (latest.id === lastSeenToolIdRef.current) return;
    lastSeenToolIdRef.current = latest.id;

    const moduleId = mapToolToModule(latest.tool);
    if (!moduleId) return;

    setActiveModulePulse({ id: moduleId, status: latest.status });
    const timer = setTimeout(() => {
      setActiveModulePulse((current) =>
        current?.id === moduleId ? null : current
      );
    }, 6000);
    return () => clearTimeout(timer);
  }, [toolExecutions]);

  // Shared voice action used by VoiceOrb, Voice module card, Mic button, and Ctrl+Space.
  // Ignores THINKING so we never open the mic mid-LLM request.
  const handleVoiceAction = useCallback(() => {
    if (assistantState === 'SPEAKING') {
      stopSpeaking();
    } else if (assistantState === 'LISTENING') {
      stopListening();
    } else if (assistantState === 'IDLE') {
      startListening();
    }
  }, [assistantState, startListening, stopListening, stopSpeaking]);

  // Global Ctrl+Space push-to-talk (active even when command input is focused; repeat guarded)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.code === 'Space') {
        if (e.repeat) return;
        e.preventDefault();
        handleVoiceAction();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleVoiceAction]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (inputCommand.trim()) {
      sendTextCommand(inputCommand);
      setInputCommand('');
    }
  };

  const handlePrefillPrompt = useCallback((prompt: string) => {
    setInputCommand(prompt);
    const input = commandInputRef.current;
    if (input) {
      input.focus();
      requestAnimationFrame(() => {
        input.setSelectionRange(prompt.length, prompt.length);
      });
    }
  }, []);

  const handleDismissAlert = useCallback(
    (id: number) => {
      dismissAlert(id);
      setAlertHistory((prev) =>
        prev.map((item) => (item.id === id ? { ...item, dismissed: true } : item))
      );
    },
    [dismissAlert]
  );

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-[#060B14] neural-grid-bg text-hud-primary font-sans">
      <TopTelemetryBar
        connectionStatus={connectionStatus}
        assistantState={assistantState}
        metrics={metrics}
      />

      <div className="flex-1 min-h-0 flex overflow-hidden">
        <NavRail
          activeView={activeView}
          onSelectView={setActiveView}
          hasActiveDoc={activeContext.active}
          activeAlertCount={reminderAlerts.length}
        />

        {/* Center Main Stage (~58-62% width on 1280-1920px) */}
        <main className="flex-1 min-w-0 min-h-0 flex flex-col overflow-hidden">
          {activeView === 'hub' ? (
            <NeuralHubStage
              assistantState={assistantState}
              activeModulePulse={activeModulePulse}
              activeContext={activeContext}
              hasDueAlerts={reminderAlerts.length > 0}
              onVoiceAction={handleVoiceAction}
              onPrefillPrompt={handlePrefillPrompt}
              onOpenView={(view) => setActiveView(view)}
            />
          ) : (
            <>
              {/* Compact Top State Strip on Sub-Views */}
              <div className="h-11 shrink-0 px-4 xl:px-6 border-b border-surface-border bg-[#070D19]/90 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className={`w-2 h-2 rounded-full shrink-0 ${getCompactStateDot(assistantState)}`} />
                  <h1 className="font-mono text-xs font-bold tracking-wider text-hud-primary truncate">
                    {VIEW_LABELS[activeView]}
                  </h1>
                  <span className="hidden sm:inline font-mono text-[10px] text-hud-dim">
                    {assistantState}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={handleVoiceAction}
                  disabled={assistantState === 'THINKING'}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border font-mono text-[10px] font-semibold transition-colors shrink-0 ${
                    assistantState === 'LISTENING'
                      ? 'bg-accent-listening border-accent-listening text-white'
                      : assistantState === 'SPEAKING'
                      ? 'bg-red-500/15 border-accent-listening/50 text-red-300 hover:bg-red-500/25'
                      : assistantState === 'THINKING'
                      ? 'bg-[#0B1220] border-surface-border text-hud-dim opacity-50 cursor-wait'
                      : 'bg-[#0B1220] border-surface-border text-hud-muted hover:text-neural-cyan hover:border-neural-cyan/50'
                  }`}
                >
                  {assistantState === 'SPEAKING' ? (
                    <>
                      <Square className="w-3 h-3 fill-current" />
                      <span>STOP</span>
                    </>
                  ) : assistantState === 'LISTENING' ? (
                    <>
                      <MicOff className="w-3 h-3" />
                      <span>FINISH</span>
                    </>
                  ) : (
                    <>
                      <Mic className="w-3 h-3" />
                      <span>TALK</span>
                    </>
                  )}
                </button>
              </div>

              {activeView === 'tools' && (
                <ToolsPanel onDirectTool={sendDirectTool} />
              )}

              {activeView === 'docs' && (
                <FileDropzone
                  activeContext={activeContext}
                  isUploading={isUploading}
                  statusMessage={statusMessage}
                  onUploadFile={uploadFile}
                  onClearContext={clearContext}
                  onDismissStatus={dismissStatus}
                />
              )}

              {activeView === 'activity' && (
                <ActivityPanel
                  toolExecutions={toolExecutions}
                  alertHistory={alertHistory}
                  onDismissAlert={handleDismissAlert}
                />
              )}
            </>
          )}
        </main>

        {/* Permanent Right Transcript & Command Dock */}
        <TranscriptDock
          assistantState={assistantState}
          transcripts={transcripts}
          toolExecutions={toolExecutions}
          reminderAlerts={reminderAlerts}
          activeContext={activeContext}
          isUploading={isUploading}
          uploadStatus={statusMessage}
          inputCommand={inputCommand}
          inputRef={commandInputRef}
          onInputChange={setInputCommand}
          onSubmitCommand={handleSubmit}
          onVoiceAction={handleVoiceAction}
          onStopSpeaking={stopSpeaking}
          onDismissAlert={handleDismissAlert}
          onClearTranscripts={clearTranscripts}
          onUploadFile={uploadFile}
          onClearDocContext={clearContext}
          onDismissUploadStatus={dismissStatus}
          onOpenDocs={() => setActiveView('docs')}
          onOpenActivity={() => setActiveView('activity')}
          onQuickPrompt={handlePrefillPrompt}
        />
      </div>
    </div>
  );
};

export default App;
