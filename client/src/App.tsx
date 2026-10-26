import React, { useState, useEffect } from 'react';
import { useAssistantSocket } from './hooks/useAssistantSocket';
import {
  Mic,
  MicOff,
  Square,
  Send,
  Radio,
  Bell,
  Cpu,
  Terminal,
  Activity,
  CheckCircle2,
  AlertTriangle,
  X,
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
    dismissAlert,
    clearTranscripts,
  } = useAssistantSocket();

  const [inputCommand, setInputCommand] = useState('');

  // Keyboard shortcut Ctrl+Space for Push-to-Talk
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

  // State Color Mappings per docs/DESIGN.md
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
    <div className="h-screen w-screen bg-obsidian text-hud-primary flex flex-col font-sans overflow-hidden">
      {/* Top HUD Status Bar */}
      <header className="h-14 border-b border-surface-border px-6 flex items-center justify-between hud-glass z-20">
        <div className="flex items-center space-x-3">
          <Activity className="w-5 h-5 text-accent-idle animate-pulse" />
          <span className="font-mono font-bold tracking-wider text-sm text-hud-primary">
            KAIRO <span className="text-hud-muted text-xs font-normal">// TACTICAL HUD v1.0</span>
          </span>
        </div>

        <div className="flex items-center space-x-4 font-mono text-xs">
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

      {/* Main Workspace Body */}
      <main className="flex-1 p-6 grid grid-cols-12 gap-6 overflow-hidden">
        {/* Left Telemetry Column (4 cols) */}
        <section className="col-span-4 flex flex-col space-y-4 overflow-hidden">
          {/* Active Reminder Alerts */}
          {reminderAlerts.length > 0 && (
            <div className="hud-glass rounded-xl p-4 border-accent-thinking/40 bg-amber-950/20">
              <div className="flex items-center justify-between mb-2">
                <span className="flex items-center space-x-2 text-xs font-mono text-accent-thinking font-bold">
                  <Bell className="w-4 h-4 animate-bounce" />
                  <span>DUE REMINDER ALERTS</span>
                </span>
                <span className="text-[10px] font-mono text-hud-muted">
                  {reminderAlerts.length} Active
                </span>
              </div>
              <div className="space-y-2 max-h-36 overflow-y-auto">
                {reminderAlerts.map((alert) => (
                  <div
                    key={alert.id}
                    className="flex items-center justify-between p-2 rounded-lg bg-black/50 border border-amber-500/20 text-xs"
                  >
                    <div>
                      <p className="font-medium text-hud-primary">{alert.title}</p>
                      <p className="text-[10px] font-mono text-hud-muted">{alert.timestamp}</p>
                    </div>
                    <button
                      onClick={() => dismissAlert(alert.id)}
                      className="p-1 hover:text-white text-hud-muted transition-colors"
                      title="Dismiss Alert"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Tool Execution Logs */}
          <div className="flex-1 hud-glass rounded-xl p-4 flex flex-col overflow-hidden">
            <div className="flex items-center justify-between mb-3 border-b border-surface-border pb-2">
              <span className="flex items-center space-x-2 text-xs font-mono font-semibold text-hud-muted">
                <Terminal className="w-4 h-4 text-accent-idle" />
                <span>TOOL TELEMETRY LOG</span>
              </span>
              <span className="text-[10px] font-mono text-hud-dim">
                {toolExecutions.length} Executed
              </span>
            </div>
            <div className="flex-1 overflow-y-auto space-y-2 pr-1 font-mono text-xs">
              {toolExecutions.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center text-hud-dim text-[11px] space-y-1">
                  <Cpu className="w-6 h-6 opacity-40" />
                  <p>Awaiting OS & Agent tool dispatches...</p>
                </div>
              ) : (
                toolExecutions.map((exec) => (
                  <div
                    key={exec.id}
                    className="p-2.5 rounded-lg bg-black/40 border border-surface-border flex flex-col space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-accent-idle">{exec.tool}()</span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded flex items-center space-x-1 ${
                          exec.status === 'success'
                            ? 'text-accent-speaking bg-emerald-500/10'
                            : 'text-accent-listening bg-red-500/10'
                        }`}
                      >
                        {exec.status === 'success' ? (
                          <CheckCircle2 className="w-3 h-3 inline mr-1" />
                        ) : (
                          <AlertTriangle className="w-3 h-3 inline mr-1" />
                        )}
                        {exec.status.toUpperCase()}
                      </span>
                    </div>
                    <p className="text-[11px] text-hud-muted truncate">{exec.detail}</p>
                    <span className="text-[9px] text-hud-dim self-end">{exec.timestamp}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </section>

        {/* Center / Right Column: Live Chat Feed & Controls (8 cols) */}
        <section className="col-span-8 flex flex-col space-y-4 overflow-hidden">
          {/* Transcript Feed Card */}
          <div className="flex-1 hud-glass rounded-xl p-5 flex flex-col overflow-hidden">
            <div className="flex items-center justify-between mb-3 border-b border-surface-border pb-2">
              <div className="flex items-center space-x-2">
                <Radio className="w-4 h-4 text-accent-speaking animate-pulse" />
                <span className="text-xs font-mono font-semibold text-hud-primary">
                  STREAMING TRANSCRIPTS
                </span>
              </div>
              <button
                onClick={clearTranscripts}
                className="text-[10px] font-mono text-hud-muted hover:text-hud-primary transition-colors px-2 py-0.5 rounded bg-surface-card hover:bg-white/10"
              >
                Clear History
              </button>
            </div>

            <div className="flex-1 overflow-y-auto space-y-3 pr-2">
              {transcripts.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center text-hud-dim text-sm space-y-2 font-mono">
                  <Activity className="w-8 h-8 opacity-30 text-accent-idle" />
                  <p>Voice socket ready. Press Ctrl+Space or speak to begin.</p>
                </div>
              ) : (
                transcripts.map((item) => (
                  <div
                    key={item.id}
                    className={`flex flex-col ${
                      item.role === 'user' ? 'items-end' : 'items-start'
                    }`}
                  >
                    <div className="flex items-center space-x-1.5 mb-1 text-[10px] font-mono text-hud-dim">
                      <span className={item.role === 'user' ? 'text-accent-idle font-bold' : 'text-accent-speaking font-bold'}>
                        {item.role.toUpperCase()}
                      </span>
                      <span>•</span>
                      <span>{item.timestamp}</span>
                    </div>
                    <div
                      className={`max-w-[80%] rounded-xl px-4 py-2.5 text-sm leading-relaxed ${
                        item.role === 'user'
                          ? 'bg-accent-idle/20 text-blue-50 border border-blue-500/30'
                          : 'bg-black/60 text-emerald-50 border border-emerald-500/30 font-mono text-[13px]'
                      }`}
                    >
                      {item.text}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Bottom Dock: Microphone Toggle & Command Input Bar */}
          <div className="hud-glass rounded-xl p-3 flex items-center space-x-3">
            {/* Mic Toggle Button */}
            <button
              onClick={assistantState === 'LISTENING' ? stopListening : startListening}
              className={`px-4 py-3 rounded-xl border flex items-center space-x-2 font-mono text-xs font-bold transition-all duration-300 ${
                assistantState === 'LISTENING'
                  ? 'bg-accent-listening border-accent-listening text-white shadow-glow-listening animate-pulse'
                  : 'hud-glass-interactive text-hud-primary hover:text-white hover:border-accent-listening/60'
              }`}
              title="Toggle Listening (Ctrl+Space)"
            >
              {assistantState === 'LISTENING' ? (
                <>
                  <MicOff className="w-4 h-4" />
                  <span>STOP MIC</span>
                </>
              ) : (
                <>
                  <Mic className="w-4 h-4 text-accent-listening" />
                  <span>LISTEN</span>
                </>
              )}
            </button>

            {/* Stop Speaking Interrupt Button */}
            {assistantState === 'SPEAKING' && (
              <button
                onClick={stopSpeaking}
                className="px-3 py-3 rounded-xl border border-red-500/40 bg-red-500/20 text-red-400 hover:bg-red-500/30 font-mono text-xs flex items-center space-x-1.5 transition-all animate-pulse"
                title="Interrupt Speech"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
                <span>INTERRUPT</span>
              </button>
            )}

            {/* Text Command Input */}
            <form onSubmit={handleSubmit} className="flex-1 flex items-center space-x-2">
              <div className="relative flex-1">
                <input
                  type="text"
                  value={inputCommand}
                  onChange={(e) => setInputCommand(e.target.value)}
                  placeholder="Enter text command or ask Kairo... (e.g., 'Set volume to 40' or 'Remind me in 5m')"
                  className="w-full bg-black/50 border border-surface-border rounded-xl px-4 py-2.5 text-xs text-hud-primary placeholder-hud-dim focus:outline-none focus:border-accent-idle focus:ring-1 focus:ring-accent-idle transition-all"
                />
              </div>

              <button
                type="submit"
                disabled={!inputCommand.trim()}
                className="px-4 py-2.5 rounded-xl border border-accent-idle/50 bg-accent-idle/20 text-accent-idle hover:bg-accent-idle hover:text-white font-mono text-xs flex items-center space-x-1.5 transition-all disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <Send className="w-3.5 h-3.5" />
                <span>SEND</span>
              </button>
            </form>
          </div>
        </section>
      </main>
    </div>
  );
};

export default App;
