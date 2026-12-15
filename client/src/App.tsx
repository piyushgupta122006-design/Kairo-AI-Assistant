import React, { useState, useEffect } from 'react';
import { useAssistantSocket } from './hooks/useAssistantSocket';
import { VoiceOrb } from './components/VoiceOrb';
import { ChatFeed } from './components/ChatFeed';
import { FileDropzone } from './components/FileDropzone';
import { SystemHUD } from './components/SystemHUD';
import {
  Mic,
  MicOff,
  Square,
  Send,
  Activity,
  Command,
} from 'lucide-react';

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

  const [inputCommand, setInputCommand] = useState('');

  // Push-to-Talk via keyboard shortcut Ctrl+Space
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.code === 'Space') {
        e.preventDefault();
        if (assistantState === 'LISTENING') {
          stopListening();
        } else {
          startListening();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [assistantState, startListening, stopListening]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (inputCommand.trim()) {
      sendTextCommand(inputCommand);
      setInputCommand('');
    }
  };

  const handleToggleListen = () => {
    if (assistantState === 'LISTENING') {
      stopListening();
    } else {
      startListening();
    }
  };

  // State Color Mappings for Top Header
  const getStateColor = (state: string) => {
    switch (state) {
      case 'LISTENING':
        return 'text-accent-listening border-accent-listening bg-red-500/10 shadow-glow-listening';
      case 'THINKING':
        return 'text-accent-thinking border-accent-thinking bg-amber-500/10 shadow-glow-thinking';
      case 'SPEAKING':
        return 'text-accent-speaking border-accent-speaking bg-emerald-500/10 shadow-glow-speaking';
      case 'IDLE':
      default:
        return 'text-accent-idle border-accent-idle bg-blue-500/10 shadow-glow-idle';
    }
  };

  const getStateDotColor = (state: string) => {
    switch (state) {
      case 'LISTENING':
        return 'bg-accent-listening animate-pulse';
      case 'THINKING':
        return 'bg-accent-thinking animate-spin';
      case 'SPEAKING':
        return 'bg-accent-speaking animate-bounce';
      case 'IDLE':
      default:
        return 'bg-accent-idle';
    }
  };

  return (
    <div className="h-screen w-screen bg-obsidian text-hud-primary flex flex-col font-sans overflow-hidden select-none">
      {/* 1. Top HUD Status Bar (Fixed 3.5rem / 56px) */}
      <header className="h-14 border-b border-surface-border px-6 flex items-center justify-between hud-glass shrink-0 z-20">
        <div className="flex items-center space-x-3">
          <Activity className="w-5 h-5 text-accent-idle animate-pulse" />
          <span className="font-mono font-bold tracking-wider text-sm text-hud-primary">
            KAIRO <span className="text-hud-muted text-xs font-normal">// TACTICAL COMMAND HUD</span>
          </span>
        </div>

        <div className="flex items-center space-x-4 font-mono text-xs">
          {/* Global Keyboard Shortcut Pill */}
          <div className="hidden md:flex items-center space-x-1.5 px-2.5 py-1 rounded-full border border-surface-border bg-black/40 text-hud-muted text-[11px]">
            <Command className="w-3 h-3 text-accent-idle" />
            <span>Ctrl+Space to Speak</span>
          </div>

          {/* Connection Status Badge */}
          <div className="flex items-center space-x-2 px-3 py-1 rounded-full border border-surface-border bg-black/40">
            <span
              className={`w-2 h-2 rounded-full ${
                connectionStatus === 'CONNECTED'
                  ? 'bg-accent-speaking shadow-[0_0_8px_#10B981]'
                  : connectionStatus === 'CONNECTING'
                  ? 'bg-accent-thinking animate-ping'
                  : 'bg-accent-listening'
              }`}
            />
            <span className="text-hud-muted">WS:</span>
            <span
              className={
                connectionStatus === 'CONNECTED'
                  ? 'text-accent-speaking font-semibold'
                  : 'text-accent-listening'
              }
            >
              {connectionStatus}
            </span>
          </div>

          {/* Assistant State Badge */}
          <div
            className={`flex items-center space-x-2 px-3 py-1 rounded-full border transition-all duration-300 ${getStateColor(
              assistantState
            )}`}
          >
            <span className={`w-2 h-2 rounded-full ${getStateDotColor(assistantState)}`} />
            <span className="font-bold tracking-wider">{assistantState}</span>
          </div>
        </div>
      </header>

      {/* 2. Main 3-Column HUD Viewport (Strict Non-Scrolling 100vh Fill) */}
      <main className="flex-1 min-h-0 grid grid-cols-12 gap-5 p-5 overflow-hidden">
        {/* Left Column: SystemHUD (25% / 3 cols) */}
        <section className="col-span-3 h-full overflow-hidden">
          <SystemHUD
            connectionStatus={connectionStatus}
            modelName="gpt-oss + qwen3.8"
            toolExecutions={toolExecutions}
            reminderAlerts={reminderAlerts}
            onDismissAlert={dismissAlert}
            onDirectTool={sendDirectTool}
          />
        </section>

        {/* Center Stage: VoiceOrb + ChatFeed + Command Dock (50% / 6 cols) */}
        <section className="col-span-6 h-full flex flex-col overflow-hidden">
          {/* Top Half: VoiceOrb Visualizer */}
          <div className="shrink-0 mb-3 hud-glass rounded-xl border border-surface-border">
            <VoiceOrb
              state={assistantState}
              onToggleListen={handleToggleListen}
              onInterrupt={stopSpeaking}
            />
          </div>

          {/* Middle Half: Live Streaming Chat Feed */}
          <div className="flex-1 min-h-0 overflow-hidden">
            <ChatFeed
              transcripts={transcripts}
              toolExecutions={toolExecutions}
              onClearHistory={clearTranscripts}
            />
          </div>

          {/* Bottom Dock: Mic Toggle + Text Command Bar */}
          <div className="shrink-0 pt-3">
            <div className="hud-glass rounded-xl p-2.5 flex items-center space-x-2.5 border border-surface-border">
              {/* Mic Toggle Button */}
              <button
                onClick={handleToggleListen}
                className={`px-3.5 py-2.5 rounded-xl border flex items-center space-x-2 font-mono text-xs font-bold transition-all duration-300 shrink-0 ${
                  assistantState === 'LISTENING'
                    ? 'bg-accent-listening border-accent-listening text-white shadow-glow-listening animate-pulse'
                    : 'hud-glass-interactive text-hud-primary hover:text-white hover:border-accent-listening/60'
                }`}
                title="Toggle Mic (Ctrl+Space)"
              >
                {assistantState === 'LISTENING' ? (
                  <>
                    <MicOff className="w-4 h-4" />
                    <span>STOP</span>
                  </>
                ) : (
                  <>
                    <Mic className="w-4 h-4 text-accent-listening" />
                    <span>TALK</span>
                  </>
                )}
              </button>

              {/* Stop Speaking Interrupt Button */}
              {assistantState === 'SPEAKING' && (
                <button
                  onClick={stopSpeaking}
                  className="px-3 py-2.5 rounded-xl border border-red-500/40 bg-red-500/20 text-red-400 hover:bg-red-500/30 font-mono text-xs flex items-center space-x-1.5 transition-all animate-pulse shrink-0"
                  title="Interrupt Speech"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                  <span>STOP</span>
                </button>
              )}

              {/* Text Command Input Form */}
              <form onSubmit={handleSubmit} className="flex-1 flex items-center space-x-2">
                <input
                  type="text"
                  value={inputCommand}
                  onChange={(e) => setInputCommand(e.target.value)}
                  placeholder="Enter command or question... (e.g. 'Set volume to 40' or 'Summarize file')"
                  className="w-full bg-black/50 border border-surface-border rounded-xl px-3.5 py-2 text-xs text-hud-primary placeholder-hud-dim focus:outline-none focus:border-accent-idle focus:ring-1 focus:ring-accent-idle transition-all"
                />

                <button
                  type="submit"
                  disabled={!inputCommand.trim()}
                  className="px-3.5 py-2 rounded-xl border border-accent-idle/50 bg-accent-idle/20 text-accent-idle hover:bg-accent-idle hover:text-white font-mono text-xs flex items-center space-x-1.5 transition-all disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
                  title="Send text command"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>SEND</span>
                </button>
              </form>
            </div>
          </div>
        </section>

        {/* Right Column: FileDropzone (25% / 3 cols) */}
        <section className="col-span-3 h-full overflow-hidden">
          <FileDropzone />
        </section>
      </main>
    </div>
  );
};

export default App;
