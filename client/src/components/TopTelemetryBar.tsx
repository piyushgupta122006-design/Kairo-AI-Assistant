import React from 'react';
import { AssistantState, ConnectionStatus, SystemMetrics } from '../types/assistant';
import { Battery, BatteryCharging, Cpu, HardDrive, Layers, Mic, MicOff, Plug } from 'lucide-react';

interface TopTelemetryBarProps {
  connectionStatus: ConnectionStatus;
  assistantState: AssistantState;
  autoBargeIn: boolean;
  onToggleAutoBargeIn: () => void;
  metrics: SystemMetrics | null;
}

const getWsBadge = (status: ConnectionStatus) => {
  switch (status) {
    case 'CONNECTED':
      return {
        label: 'ONLINE',
        dotClass: 'bg-accent-speaking',
        textClass: 'text-accent-speaking',
      };
    case 'CONNECTING':
      return {
        label: 'RECONNECTING',
        dotClass: 'bg-accent-thinking animate-pulse',
        textClass: 'text-accent-thinking',
      };
    case 'DISCONNECTED':
    case 'ERROR':
    default:
      return {
        label: 'OFFLINE',
        dotClass: 'bg-accent-listening',
        textClass: 'text-accent-listening',
      };
  }
};

const getStateBadge = (state: AssistantState) => {
  switch (state) {
    case 'LISTENING':
      return {
        pill: 'text-accent-listening border-accent-listening/60 bg-red-500/10',
        dot: 'bg-accent-listening animate-pulse',
      };
    case 'THINKING':
      return {
        pill: 'text-accent-thinking border-accent-thinking/60 bg-amber-500/10',
        dot: 'bg-accent-thinking animate-pulse',
      };
    case 'SPEAKING':
      return {
        pill: 'text-accent-speaking border-accent-speaking/60 bg-emerald-500/10',
        dot: 'bg-accent-speaking animate-pulse',
      };
    case 'IDLE':
    default:
      return {
        pill: 'text-neural-cyan border-neural-cyan/40 bg-cyan-500/10',
        dot: 'bg-neural-cyan',
      };
  }
};

export const TopTelemetryBar: React.FC<TopTelemetryBarProps> = ({
  connectionStatus,
  assistantState,
  autoBargeIn,
  onToggleAutoBargeIn,
  metrics,
}) => {
  const ws = getWsBadge(connectionStatus);
  const stateBadge = getStateBadge(assistantState);

  const cpuText =
    metrics?.status === 'success' && metrics.cpu_percent !== null
      ? `${Math.round(metrics.cpu_percent)}%`
      : '--';

  const ramText =
    metrics?.status === 'success' && metrics.ram_percent !== null
      ? `${Math.round(metrics.ram_percent)}%`
      : '--';

  const ramTooltip =
    metrics?.status === 'success' && metrics.ram_available_gb !== null
      ? `RAM available: ${metrics.ram_available_gb.toFixed(1)} GB`
      : 'RAM telemetry unavailable';

  const hasBattery = metrics?.status === 'success' && metrics.has_battery;
  const batteryText =
    metrics?.status !== 'success'
      ? '--'
      : hasBattery && metrics.battery_percent !== null
      ? `${Math.round(metrics.battery_percent)}%`
      : 'AC';

  const batteryTooltip =
    metrics?.status !== 'success'
      ? 'Battery telemetry unavailable'
      : hasBattery
      ? metrics.battery_plugged
        ? 'Battery charging / plugged in'
        : 'Running on battery'
      : 'Continuous AC power (no battery detected)';

  return (
    <header className="h-12 2xl:h-[52px] shrink-0 border-b border-surface-border bg-[#070D19] px-2.5 lg:px-4 flex items-center justify-between gap-2 lg:gap-3 z-20">
      {/* Brand */}
      <div className="flex items-center space-x-2 min-w-0 shrink-0">
        <span className="relative flex h-6 w-6 items-center justify-center rounded-md border border-neural-cyan/40 bg-cyan-500/10 shrink-0">
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" aria-hidden="true">
            <circle cx="12" cy="12" r="3" fill="#22D3EE" />
            <circle cx="12" cy="12" r="8" fill="none" stroke="#8B5CF6" strokeWidth="1.5" opacity="0.85" />
          </svg>
        </span>
        <span className="font-mono text-xs 2xl:text-sm font-bold tracking-[0.14em] text-hud-primary whitespace-nowrap">
          KAIRO
          <span className="hidden lg:inline">
            {' '}
            <span className="text-neural-cyan">•</span>{' '}
            <span className="text-hud-muted font-medium">NEURAL HUB</span>
          </span>
        </span>
      </div>

      {/* Live Telemetry Strip */}
      <div className="flex items-center gap-1.5 lg:gap-2 font-mono text-[11px] min-w-0">
        {/* WS Status */}
        <div
          className="flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border border-surface-border bg-[#0B1220] whitespace-nowrap shrink-0"
          title={`WebSocket status: ${connectionStatus}`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${ws.dotClass}`} />
          <span className={`font-semibold tracking-wider ${ws.textClass}`}>
            {connectionStatus === 'CONNECTING' ? (
              <>
                <span className="lg:hidden">SYNC</span>
                <span className="hidden lg:inline">{ws.label}</span>
              </>
            ) : (
              ws.label
            )}
          </span>
        </div>

        {/* CPU */}
        <div
          className="hidden md:flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border border-surface-border bg-[#0B1220] whitespace-nowrap shrink-0"
          title="Live host CPU utilization"
        >
          <Cpu className="w-3.5 h-3.5 text-neural-cyan shrink-0" />
          <span className="text-hud-dim">CPU</span>
          <span className="text-hud-primary font-semibold tabular-nums">{cpuText}</span>
        </div>

        {/* RAM */}
        <div
          className="hidden md:flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border border-surface-border bg-[#0B1220] whitespace-nowrap shrink-0"
          title={ramTooltip}
        >
          <HardDrive className="w-3.5 h-3.5 text-neural-violet shrink-0" />
          <span className="text-hud-dim">RAM</span>
          <span className="text-hud-primary font-semibold tabular-nums">{ramText}</span>
        </div>

        {/* Battery */}
        <div
          className="hidden lg:flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border border-surface-border bg-[#0B1220] whitespace-nowrap shrink-0"
          title={batteryTooltip}
        >
          {metrics?.status === 'success' && !hasBattery ? (
            <Plug className="w-3.5 h-3.5 text-accent-speaking shrink-0" />
          ) : hasBattery && metrics?.battery_plugged ? (
            <BatteryCharging className="w-3.5 h-3.5 text-accent-speaking shrink-0" />
          ) : (
            <Battery className="w-3.5 h-3.5 text-neural-cyan shrink-0" />
          )}
          <span className="text-hud-dim">BAT</span>
          <span className="text-hud-primary font-semibold tabular-nums">{batteryText}</span>
        </div>

        {/* Dual-Model Pill */}
        <div
          className="hidden xl:flex items-center space-x-1.5 px-2.5 py-1 rounded-md border border-neural-violet/35 bg-violet-500/10 text-violet-200 whitespace-nowrap shrink-0"
          title="Primary: openai/gpt-oss-120b | Vision: qwen/qwen3.8-27b"
        >
          <Layers className="w-3.5 h-3.5 text-neural-violet shrink-0" />
          <span className="font-semibold">gpt-oss + qwen3.8</span>
        </div>

        {/* Auto-Barge-In Toggle */}
        <button
          type="button"
          onClick={onToggleAutoBargeIn}
          aria-pressed={autoBargeIn}
          aria-label={`Auto-Barge-In: ${autoBargeIn ? 'ON' : 'OFF'}`}
          title={
            autoBargeIn
              ? 'Auto-Barge-In ON: mic voice automatically interrupts speech. Click to disable for speakers (Ctrl+Space / Stop always works).'
              : 'Auto-Barge-In OFF: prevents speaker self-interruption. Manual Ctrl+Space / Stop still interrupts immediately.'
          }
          className={`flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border whitespace-nowrap shrink-0 transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${
            autoBargeIn
              ? 'border-neural-cyan/40 bg-cyan-500/10 text-neural-cyan hover:bg-cyan-500/20'
              : 'border-accent-thinking/45 bg-amber-500/10 text-accent-thinking hover:bg-amber-500/20'
          }`}
        >
          {autoBargeIn ? (
            <Mic className="w-3.5 h-3.5 shrink-0" />
          ) : (
            <MicOff className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="hidden sm:inline font-semibold">
            Barge-In: {autoBargeIn ? 'ON' : 'OFF'}
          </span>
          <span className="sm:hidden font-semibold">
            BI: {autoBargeIn ? 'ON' : 'OFF'}
          </span>
        </button>

        {/* Assistant State Pill */}
        <div
          className={`flex items-center space-x-1.5 px-2 xl:px-2.5 py-1 rounded-md border whitespace-nowrap shrink-0 transition-colors duration-200 ${stateBadge.pill}`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${stateBadge.dot}`} />
          <span className="font-bold tracking-wider">{assistantState}</span>
        </div>
      </div>
    </header>
  );
};
