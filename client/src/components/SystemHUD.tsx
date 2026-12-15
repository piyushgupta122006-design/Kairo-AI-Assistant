import React from 'react';
import { ConnectionStatus, ToolExecutionItem, ReminderAlertItem } from '../types/assistant';
import {
  Activity,
  Bell,
  Cpu,
  Terminal,
  CheckCircle2,
  AlertTriangle,
  X,
  VolumeX,
  Camera,
  Lock,
  Layers,
} from 'lucide-react';

interface SystemHUDProps {
  connectionStatus: ConnectionStatus;
  modelName?: string;
  toolExecutions: ToolExecutionItem[];
  reminderAlerts: ReminderAlertItem[];
  onDismissAlert: (id: number) => void;
  onDirectTool: (tool: string, args?: Record<string, unknown>) => void;
}

export const SystemHUD: React.FC<SystemHUDProps> = ({
  connectionStatus,
  modelName = 'gpt-oss + qwen3.8',
  toolExecutions,
  reminderAlerts,
  onDismissAlert,
  onDirectTool,
}) => {
  return (
    <div className="flex flex-col h-full overflow-hidden space-y-3.5">
      {/* 1. System Telemetry & Model Status Header Card */}
      <div className="hud-glass rounded-xl p-3.5 border border-surface-border shrink-0">
        <div className="flex items-center justify-between pb-2 mb-2 border-b border-surface-border">
          <div className="flex items-center space-x-2">
            <Cpu className="w-4 h-4 text-accent-idle" />
            <span className="text-xs font-mono font-bold tracking-wider text-hud-primary">
              SYSTEM TELEMETRY
            </span>
          </div>
          <span className="text-[10px] font-mono text-hud-muted">v1.0</span>
        </div>

        {/* Badges: WS Connection & Model */}
        <div className="grid grid-cols-1 2xl:grid-cols-2 gap-2 text-xs font-mono">
          {/* WS Connection Pill */}
          <div className="min-w-0 p-2 rounded-lg bg-black/40 border border-surface-border flex flex-col space-y-1">
            <span className="text-[9px] text-hud-dim uppercase tracking-wider">WebSocket</span>
            <div className="flex items-center space-x-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  connectionStatus === 'CONNECTED'
                    ? 'bg-accent-speaking shadow-[0_0_8px_#10B981]'
                    : connectionStatus === 'CONNECTING'
                    ? 'bg-accent-thinking animate-ping'
                    : 'bg-accent-listening'
                }`}
              />
              <span
                className={`text-[11px] font-semibold truncate ${
                  connectionStatus === 'CONNECTED'
                    ? 'text-accent-speaking'
                    : connectionStatus === 'CONNECTING'
                    ? 'text-accent-thinking'
                    : 'text-accent-listening'
                }`}
              >
                {connectionStatus}
              </span>
            </div>
          </div>

          {/* Model Pill */}
          <div className="min-w-0 p-2 rounded-lg bg-black/40 border border-surface-border flex flex-col space-y-1">
            <span className="text-[9px] text-hud-dim uppercase tracking-wider">Brain Model</span>
            <div
              className="flex items-center space-x-1 text-accent-idle min-w-0"
              title={
                modelName === 'gpt-oss + qwen3.8'
                  ? 'Primary: openai/gpt-oss-120b | Vision: qwen/qwen3.8-27b'
                  : modelName
              }
            >
              <Layers className="w-3 h-3 shrink-0" />
              <span className="text-[11px] font-bold truncate">{modelName}</span>
            </div>
          </div>
        </div>
      </div>

      {/* 2. Quick-Trigger OS Automation Panel */}
      <div className="hud-glass rounded-xl p-3.5 border border-surface-border shrink-0">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-mono font-bold tracking-wider text-hud-primary">
            QUICK OS ACTIONS
          </span>
          <span className="text-[9px] font-mono text-hud-dim">FALLBACK</span>
        </div>

        <div className="grid grid-cols-3 gap-2">
          {/* Mute Button */}
          <button
            onClick={() => onDirectTool('mute_volume')}
            className="p-2.5 rounded-lg bg-black/40 hover:bg-surface-card border border-surface-border hover:border-accent-idle/50 text-hud-primary hover:text-white flex flex-col items-center justify-center space-y-1.5 transition-all text-center group"
            title="Toggle Mute Volume"
          >
            <VolumeX className="w-4 h-4 text-accent-idle group-hover:scale-110 transition-transform" />
            <span className="text-[10px] font-mono font-semibold">MUTE</span>
          </button>

          {/* Screenshot Button */}
          <button
            onClick={() => onDirectTool('take_screenshot')}
            className="p-2.5 rounded-lg bg-black/40 hover:bg-surface-card border border-surface-border hover:border-accent-idle/50 text-hud-primary hover:text-white flex flex-col items-center justify-center space-y-1.5 transition-all text-center group"
            title="Capture Screenshot"
          >
            <Camera className="w-4 h-4 text-accent-speaking group-hover:scale-110 transition-transform" />
            <span className="text-[10px] font-mono font-semibold">SCREEN</span>
          </button>

          {/* Lock Screen Button */}
          <button
            onClick={() => onDirectTool('lock_screen')}
            className="p-2.5 rounded-lg bg-black/40 hover:bg-surface-card border border-surface-border hover:border-accent-listening/50 text-hud-primary hover:text-white flex flex-col items-center justify-center space-y-1.5 transition-all text-center group"
            title="Lock Windows Screen"
          >
            <Lock className="w-4 h-4 text-accent-listening group-hover:scale-110 transition-transform" />
            <span className="text-[10px] font-mono font-semibold">LOCK</span>
          </button>
        </div>
      </div>

      {/* 3. Due Reminder Alerts (Displays WebSocket alerts) */}
      {reminderAlerts.length > 0 && (
        <div className="hud-glass rounded-xl p-3 border border-amber-500/40 bg-amber-950/20 shrink-0">
          <div className="flex items-center justify-between mb-2">
            <span className="flex items-center space-x-1.5 text-xs font-mono text-accent-thinking font-bold">
              <Bell className="w-3.5 h-3.5 animate-bounce" />
              <span>DUE ALERTS</span>
            </span>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-500/20 text-accent-thinking">
              {reminderAlerts.length}
            </span>
          </div>

          <div className="space-y-1.5 max-h-32 overflow-y-auto pr-1">
            {reminderAlerts.map((alert) => (
              <div
                key={alert.id}
                className="flex items-center justify-between p-2 rounded-lg bg-black/60 border border-amber-500/20 text-xs"
              >
                <div className="overflow-hidden pr-2">
                  <p className="font-medium text-hud-primary truncate">{alert.title}</p>
                  <p className="text-[10px] font-mono text-hud-muted">{alert.timestamp}</p>
                </div>
                <button
                  onClick={() => onDismissAlert(alert.id)}
                  className="p-1 hover:text-white text-hud-muted transition-colors shrink-0"
                  title="Dismiss alert"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 4. Tool Execution Telemetry Log */}
      <div className="flex-1 min-h-0 hud-glass rounded-xl p-3.5 border border-surface-border flex flex-col overflow-hidden">
        <div className="flex items-center justify-between pb-2 mb-2 border-b border-surface-border shrink-0">
          <div className="flex items-center space-x-1.5">
            <Terminal className="w-3.5 h-3.5 text-accent-idle" />
            <span className="text-xs font-mono font-bold tracking-wider text-hud-primary">
              TOOL DISPATCH LOG
            </span>
          </div>
          <span className="text-[10px] font-mono text-hud-dim">
            {toolExecutions.length} Calls
          </span>
        </div>

        {/* Scrollable Tool Feed */}
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-1 font-mono text-xs">
          {toolExecutions.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-hud-dim text-[11px] space-y-1.5 text-center">
              <Activity className="w-5 h-5 opacity-40 text-accent-idle" />
              <p>Awaiting tool dispatches...</p>
            </div>
          ) : (
            toolExecutions.map((exec) => {
              const isSuccess = exec.status === 'success';
              return (
                <div
                  key={exec.id}
                  className="p-2 rounded-lg bg-black/40 border border-surface-border flex flex-col space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-accent-idle text-[11px] truncate">
                      {exec.tool}()
                    </span>
                    <span
                      className={`text-[9px] px-1.5 py-0.5 rounded flex items-center space-x-1 shrink-0 ${
                        isSuccess
                          ? 'text-accent-speaking bg-emerald-500/10'
                          : 'text-accent-listening bg-red-500/10'
                      }`}
                    >
                      {isSuccess ? (
                        <CheckCircle2 className="w-2.5 h-2.5 mr-0.5" />
                      ) : (
                        <AlertTriangle className="w-2.5 h-2.5 mr-0.5" />
                      )}
                      <span>{exec.status.toUpperCase()}</span>
                    </span>
                  </div>
                  <p className="text-[10px] text-hud-muted truncate" title={exec.detail}>
                    {exec.detail}
                  </p>
                  <span className="text-[9px] text-hud-dim self-end">{exec.timestamp}</span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};

