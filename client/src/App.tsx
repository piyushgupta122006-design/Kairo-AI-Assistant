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
import { NeuralHubStage, ModulePulseMap } from './components/NeuralHubStage';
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
    autoBargeIn,
    transcripts,
    toolExecutions,
    reminderAlerts,
    startListening,
    stopListening,
    sendTextCommand,
    stopSpeaking,
    sendDirectTool,
    setAutoBargeIn,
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
  const [isDockOpen, setIsDockOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  );
  const [inputCommand, setInputCommand] = useState('');
  const [alertHistory, setAlertHistory] = useState<ReminderHistoryItem[]>([]);
  const [modulePulses, setModulePulses] = useState<ModulePulseMap>({});

  const commandInputRef = useRef<HTMLInputElement>(null);
  const lastSeenToolIdRef = useRef<string | null>(null);
  const prevDocKeyRef = useRef<string | null>(null);
  const pulseTimersRef = useRef<Map<ModuleId, ReturnType<typeof setTimeout>>>(new Map());
  const pulseTokenRef = useRef(0);

  // Clear all active module pulse timers strictly on unmount
  useEffect(() => {
    const timers = pulseTimersRef.current;
    return () => {
      timers.forEach((timer) => clearTimeout(timer));
      timers.clear();
    };
  }, []);

  const triggerModulePulse = useCallback((moduleId: ModuleId, status: 'success' | 'error') => {
    const existingTimer = pulseTimersRef.current.get(moduleId);
    if (existingTimer) {
      clearTimeout(existingTimer);
    }
    const token = ++pulseTokenRef.current;
    setModulePulses((prev) => ({ ...prev, [moduleId]: { status, token } }));

    const timer = setTimeout(() => {
      pulseTimersRef.current.delete(moduleId);
      setModulePulses((prev) => {
        const current = prev[moduleId];
        if (!current || current.token !== token) return prev;
        const next = { ...prev };
        delete next[moduleId];
        return next;
      });
    }, 6000);
    pulseTimersRef.current.set(moduleId, timer);
  }, []);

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

  // Pulse every newly appended tool execution without clobbering concurrent module timers
  useEffect(() => {
    if (toolExecutions.length === 0) return;

    let startIndex = 0;
    if (lastSeenToolIdRef.current !== null) {
      const lastIdx = toolExecutions.findIndex((item) => item.id === lastSeenToolIdRef.current);
      startIndex = lastIdx >= 0 ? lastIdx + 1 : 0;
    }

    const unseen = toolExecutions.slice(startIndex);
    if (unseen.length === 0) return;

    lastSeenToolIdRef.current = unseen[unseen.length - 1].id;
    for (const exec of unseen) {
      const moduleId = mapToolToModule(exec.tool);
      if (moduleId) {
        triggerModulePulse(moduleId, exec.status);
      }
    }
  }, [toolExecutions, triggerModulePulse]);

  // Pulse Document Reader cleanly whenever a document becomes active or changes
  useEffect(() => {
    const currentKey =
      activeContext.active && activeContext.filename
        ? `${activeContext.filename}:${activeContext.char_count}`
        : null;
    if (currentKey && currentKey !== prevDocKeyRef.current) {
      triggerModulePulse('docs', 'success');
    }
    prevDocKeyRef.current = currentKey;
  }, [activeContext.active, activeContext.filename, activeContext.char_count, triggerModulePulse]);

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
    setIsDockOpen(true);
    requestAnimationFrame(() => {
      const input = commandInputRef.current;
      if (input) {
        input.focus();
        input.setSelectionRange(prompt.length, prompt.length);
      } else {
        requestAnimationFrame(() => {
          const retryInput = commandInputRef.current;
          if (retryInput) {
            retryInput.focus();
            retryInput.setSelectionRange(prompt.length, prompt.length);
          }
        });
      }
    });
  }, []);

  const handleUploadFile = useCallback(
    async (file: File): Promise<boolean> => {
      const ok = await uploadFile(file);
      if (ok) {
        triggerModulePulse('docs', 'success');
      }
      return ok;
    },
    [uploadFile, triggerModulePulse]
  );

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
        autoBargeIn={autoBargeIn}
        onToggleAutoBargeIn={() => setAutoBargeIn(!autoBargeIn)}
        metrics={metrics}
      />

      <div className="relative flex-1 min-h-0 flex overflow-hidden">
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
              modulePulses={modulePulses}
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
                  onUploadFile={handleUploadFile}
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

        {/* Collapsible Right Transcript & Command Dock */}
        <TranscriptDock
          isOpen={isDockOpen}
          onToggleOpen={() => setIsDockOpen((prev) => !prev)}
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
          onUploadFile={handleUploadFile}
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
