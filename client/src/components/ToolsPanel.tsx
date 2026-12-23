import React from 'react';
import {
  Calculator,
  Camera,
  Code2,
  FileCode2,
  FolderOpen,
  Globe,
  Lock,
  SquareTerminal,
  Terminal,
  VolumeX,
} from 'lucide-react';

interface ToolsPanelProps {
  onDirectTool: (tool: string, args?: Record<string, unknown>) => void;
}

const WHITELISTED_APPS: Array<{
  appName: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { appName: 'chrome', label: 'Chrome', icon: Globe },
  { appName: 'code', label: 'VS Code', icon: Code2 },
  { appName: 'terminal', label: 'Terminal', icon: SquareTerminal },
  { appName: 'explorer', label: 'Explorer', icon: FolderOpen },
  { appName: 'notepad', label: 'Notepad', icon: FileCode2 },
  { appName: 'calc', label: 'Calculator', icon: Calculator },
  { appName: 'cmd', label: 'CMD', icon: Terminal },
];

export const ToolsPanel: React.FC<ToolsPanelProps> = ({ onDirectTool }) => {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto p-4 xl:p-6 space-y-5">
      {/* Quick OS Actions */}
      <section className="neural-panel rounded-xl p-4 xl:p-5 space-y-3">
        <div className="flex items-center justify-between border-b border-surface-border pb-2.5">
          <h2 className="font-mono text-xs font-bold tracking-wider text-hud-primary">
            QUICK OS ACTIONS
          </h2>
          <span className="font-mono text-[10px] text-neural-cyan">DIRECT DISPATCH</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <button
            type="button"
            onClick={() => onDirectTool('mute_volume')}
            className="neural-panel-interactive rounded-xl p-4 flex flex-col items-center justify-center gap-2 text-center focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
          >
            <span className="w-10 h-10 rounded-lg bg-cyan-500/10 border border-neural-cyan/35 flex items-center justify-center">
              <VolumeX className="w-5 h-5 text-neural-cyan" />
            </span>
            <span className="font-mono text-xs font-semibold text-hud-primary">Mute Toggle</span>
            <span className="text-[10px] font-mono text-hud-muted">mute_volume()</span>
          </button>

          <button
            type="button"
            onClick={() => onDirectTool('take_screenshot')}
            className="neural-panel-interactive rounded-xl p-4 flex flex-col items-center justify-center gap-2 text-center focus:outline-none focus-visible:ring-1 focus-visible:ring-accent-speaking"
          >
            <span className="w-10 h-10 rounded-lg bg-emerald-500/10 border border-accent-speaking/35 flex items-center justify-center">
              <Camera className="w-5 h-5 text-accent-speaking" />
            </span>
            <span className="font-mono text-xs font-semibold text-hud-primary">Screenshot</span>
            <span className="text-[10px] font-mono text-hud-muted">take_screenshot()</span>
          </button>

          <button
            type="button"
            onClick={() => onDirectTool('lock_screen')}
            className="neural-panel-interactive rounded-xl p-4 flex flex-col items-center justify-center gap-2 text-center hover:border-accent-listening/60 focus:outline-none focus-visible:ring-1 focus-visible:ring-accent-listening"
          >
            <span className="w-10 h-10 rounded-lg bg-red-500/10 border border-accent-listening/40 flex items-center justify-center">
              <Lock className="w-5 h-5 text-accent-listening" />
            </span>
            <span className="font-mono text-xs font-semibold text-hud-primary">Lock Screen</span>
            <span className="text-[10px] font-mono text-hud-muted">lock_screen()</span>
          </button>
        </div>
      </section>

      {/* Whitelisted App Launchers */}
      <section className="neural-panel rounded-xl p-4 xl:p-5 space-y-3">
        <div className="flex items-center justify-between border-b border-surface-border pb-2.5">
          <h2 className="font-mono text-xs font-bold tracking-wider text-hud-primary">
            WHITELISTED APP LAUNCHERS
          </h2>
          <span className="font-mono text-[10px] text-hud-muted">
            {WHITELISTED_APPS.length} allowed
          </span>
        </div>

        <div className="grid grid-cols-2 xl:grid-cols-3 gap-2.5">
          {WHITELISTED_APPS.map(({ appName, label, icon: Icon }) => (
            <button
              key={appName}
              type="button"
              onClick={() => onDirectTool('launch_app', { app_name: appName })}
              className="neural-panel-interactive rounded-lg px-3 py-3 flex items-center gap-2.5 text-left focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
            >
              <span className="w-8 h-8 rounded-md bg-violet-500/10 border border-neural-violet/35 flex items-center justify-center shrink-0">
                <Icon className="w-4 h-4 text-neural-violet" />
              </span>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-hud-primary truncate">{label}</div>
                <div className="text-[10px] font-mono text-hud-dim truncate">{appName}</div>
              </div>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
};
