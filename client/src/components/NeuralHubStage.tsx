import React from 'react';
import { AssistantState, DocumentContext, ModuleId } from '../types/assistant';
import { VoiceOrb } from './VoiceOrb';
import {
  Bell,
  Eye,
  FileText,
  Globe,
  Mic,
  Terminal,
} from 'lucide-react';

interface NeuralHubStageProps {
  assistantState: AssistantState;
  activeModulePulse: { id: ModuleId; status: 'success' | 'error' } | null;
  activeContext: DocumentContext;
  hasDueAlerts: boolean;
  onVoiceAction: () => void;
  onPrefillPrompt: (prompt: string) => void;
  onOpenView: (view: 'tools' | 'docs' | 'activity') => void;
}

interface ModuleCardConfig {
  id: ModuleId;
  title: string;
  subtitle: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
  side: 'left' | 'right';
  tracePath: string;
  traceAccent: string;
  onClick: () => void;
  badge?: string | null;
  isActive: boolean;
  tone: 'cyan' | 'violet' | 'red' | 'amber' | 'emerald';
}

const TONE_CLASSES: Record<
  ModuleCardConfig['tone'],
  { border: string; iconBox: string; iconText: string; stroke: string; badge: string }
> = {
  cyan: {
    border: 'border-neural-cyan/70 shadow-glow-idle',
    iconBox: 'bg-cyan-500/15 border-neural-cyan/50',
    iconText: 'text-neural-cyan',
    stroke: '#22D3EE',
    badge: 'bg-cyan-500/15 text-neural-cyan border-neural-cyan/40',
  },
  violet: {
    border: 'border-neural-violet/70 shadow-[0_0_20px_rgba(139,92,246,0.28)]',
    iconBox: 'bg-violet-500/15 border-neural-violet/50',
    iconText: 'text-neural-violet',
    stroke: '#8B5CF6',
    badge: 'bg-violet-500/15 text-violet-300 border-neural-violet/40',
  },
  red: {
    border: 'border-accent-listening/80 shadow-glow-listening',
    iconBox: 'bg-red-500/15 border-accent-listening/60',
    iconText: 'text-accent-listening',
    stroke: '#EF4444',
    badge: 'bg-red-500/15 text-red-300 border-accent-listening/50',
  },
  amber: {
    border: 'border-accent-thinking/80 shadow-glow-thinking',
    iconBox: 'bg-amber-500/15 border-accent-thinking/60',
    iconText: 'text-accent-thinking',
    stroke: '#F59E0B',
    badge: 'bg-amber-500/15 text-amber-300 border-accent-thinking/50',
  },
  emerald: {
    border: 'border-accent-speaking/80 shadow-glow-speaking',
    iconBox: 'bg-emerald-500/15 border-accent-speaking/60',
    iconText: 'text-accent-speaking',
    stroke: '#10B981',
    badge: 'bg-emerald-500/15 text-emerald-300 border-accent-speaking/50',
  },
};

export const NeuralHubStage: React.FC<NeuralHubStageProps> = ({
  assistantState,
  activeModulePulse,
  activeContext,
  hasDueAlerts,
  onVoiceAction,
  onPrefillPrompt,
  onOpenView,
}) => {
  const pulseFor = (id: ModuleId) => (activeModulePulse?.id === id ? activeModulePulse : null);

  const voiceActive = assistantState === 'LISTENING' || assistantState === 'SPEAKING';
  const voiceTone: ModuleCardConfig['tone'] =
    assistantState === 'LISTENING' ? 'red' : assistantState === 'SPEAKING' ? 'emerald' : 'cyan';

  const visionPulse = pulseFor('vision');
  const searchPulse = pulseFor('search');
  const osPulse = pulseFor('os');
  const docsPulse = pulseFor('docs');
  const healthPulse = pulseFor('health');

  const modules: ModuleCardConfig[] = [
    // Left 3 Nodes (Input / Perception / Knowledge)
    {
      id: 'voice',
      title: 'Voice & Barge-In',
      subtitle: 'Whisper + SAPI5',
      hint: voiceActive ? (assistantState === 'LISTENING' ? 'Listening' : 'Speaking') : 'Toggle mic',
      icon: Mic,
      side: 'left',
      tracePath: 'M 260 100 C 370 100, 390 255, 500 285',
      traceAccent: '#22D3EE',
      onClick: onVoiceAction,
      isActive: voiceActive,
      tone: voiceTone,
      badge: voiceActive ? assistantState : null,
    },
    {
      id: 'vision',
      title: 'Screen Vision',
      subtitle: 'qwen3.8-27b',
      hint: 'Prefill prompt',
      icon: Eye,
      side: 'left',
      tracePath: 'M 260 300 L 500 300',
      traceAccent: '#8B5CF6',
      onClick: () => onPrefillPrompt('What is on my screen?'),
      isActive: Boolean(visionPulse),
      tone: visionPulse?.status === 'error' ? 'red' : 'violet',
      badge: visionPulse ? (visionPulse.status === 'error' ? 'ERROR' : 'ACTIVE') : null,
    },
    {
      id: 'search',
      title: 'Web Search',
      subtitle: 'ddgs',
      hint: 'Prefill search',
      icon: Globe,
      side: 'left',
      tracePath: 'M 260 500 C 370 500, 390 345, 500 315',
      traceAccent: '#22D3EE',
      onClick: () => onPrefillPrompt('Search '),
      isActive: Boolean(searchPulse),
      tone: searchPulse?.status === 'error' ? 'red' : 'cyan',
      badge: searchPulse ? (searchPulse.status === 'error' ? 'ERROR' : 'ACTIVE') : null,
    },
    // Right 3 Nodes (Action / Context / Autonomy)
    {
      id: 'os',
      title: 'OS Automation',
      subtitle: 'Volume / Lock / Apps',
      hint: 'Open Tools',
      icon: Terminal,
      side: 'right',
      tracePath: 'M 740 100 C 630 100, 610 255, 500 285',
      traceAccent: '#8B5CF6',
      onClick: () => onOpenView('tools'),
      isActive: Boolean(osPulse),
      tone: osPulse?.status === 'error' ? 'red' : 'emerald',
      badge: osPulse ? (osPulse.status === 'error' ? 'ERROR' : 'ACTIVE') : null,
    },
    {
      id: 'docs',
      title: 'Document Reader',
      subtitle: 'PDF / DOCX / Code',
      hint: 'Open Docs',
      icon: FileText,
      side: 'right',
      tracePath: 'M 740 300 L 500 300',
      traceAccent: '#22D3EE',
      onClick: () => onOpenView('docs'),
      isActive: Boolean(docsPulse) || activeContext.active,
      tone: docsPulse?.status === 'error' ? 'red' : 'cyan',
      badge: activeContext.active && activeContext.filename ? activeContext.filename : null,
    },
    {
      id: 'health',
      title: 'Reminders & Health',
      subtitle: 'APScheduler + psutil',
      hint: 'Open Activity',
      icon: Bell,
      side: 'right',
      tracePath: 'M 740 500 C 630 500, 610 345, 500 315',
      traceAccent: '#F59E0B',
      onClick: () => onOpenView('activity'),
      isActive: hasDueAlerts || Boolean(healthPulse),
      tone: healthPulse?.status === 'error' ? 'red' : hasDueAlerts ? 'amber' : 'emerald',
      badge: hasDueAlerts ? 'DUE ALERT' : healthPulse ? (healthPulse.status === 'error' ? 'ERROR' : 'ACTIVE') : null,
    },
  ];

  const leftModules = modules.filter((m) => m.side === 'left');
  const rightModules = modules.filter((m) => m.side === 'right');

  const renderCard = (mod: ModuleCardConfig) => {
    const Icon = mod.icon;
    const tone = TONE_CLASSES[mod.tone];
    return (
      <button
        key={mod.id}
        type="button"
        onClick={mod.onClick}
        className={`neural-node-card relative z-10 w-full text-left rounded-xl p-3 xl:p-4 flex flex-col gap-2 focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${
          mod.isActive ? tone.border : ''
        }`}
      >
        <div className="flex items-start justify-between gap-2 min-w-0">
          <span
            className={`w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 transition-colors ${
              mod.isActive
                ? tone.iconBox
                : 'bg-[#0E1728] border-surface-border'
            }`}
          >
            <Icon className={`w-4 h-4 ${mod.isActive ? tone.iconText : 'text-hud-muted'}`} />
          </span>

          {mod.badge && (
            <span
              className={`max-w-[130px] truncate px-1.5 py-0.5 rounded border font-mono text-[9px] font-semibold tracking-wider ${tone.badge}`}
              title={mod.badge}
            >
              {mod.badge}
            </span>
          )}
        </div>

        <div className="min-w-0">
          <div className="text-xs xl:text-[13px] font-semibold text-hud-primary leading-tight truncate">
            {mod.title}
          </div>
          <div className="text-[10px] xl:text-[11px] font-mono text-hud-muted mt-0.5 truncate">
            {mod.subtitle}
          </div>
        </div>

        <div className="flex items-center justify-between text-[10px] font-mono text-hud-dim pt-1 border-t border-white/[0.06]">
          <span className="truncate">{mod.hint}</span>
          <span aria-hidden="true" className={mod.isActive ? tone.iconText : 'text-hud-dim'}>
            →
          </span>
        </div>
      </button>
    );
  };

  return (
    <div className="h-full w-full min-h-0 min-w-0 flex items-center justify-center p-3 lg:p-4 xl:p-6 overflow-y-auto lg:overflow-hidden">
      {/* Shared wrapper locks SVG viewBox traces strictly to 3-row card centers from 720p to 1080p */}
      <div className="relative w-full h-full max-h-[600px] min-h-0">
        {/* Responsive Vector Trace Layer (zero SVG filters / blur) */}
        <svg
          viewBox="0 0 1000 600"
          preserveAspectRatio="none"
          aria-hidden="true"
          className="hidden lg:block pointer-events-none absolute inset-0 w-full h-full z-0"
        >
          {modules.map((mod) => {
            const tone = TONE_CLASSES[mod.tone];
            return (
              <path
                key={mod.id}
                d={mod.tracePath}
                fill="none"
                stroke={mod.isActive ? tone.stroke : mod.traceAccent}
                strokeWidth={mod.isActive ? 2 : 1.25}
                strokeOpacity={mod.isActive ? 0.82 : 0.24}
                vectorEffect="non-scaling-stroke"
              />
            );
          })}
          {/* Subtle central alignment ring marker */}
          <circle
            cx="500"
            cy="300"
            r="6"
            fill="none"
            stroke="#22D3EE"
            strokeWidth="1"
            strokeOpacity="0.2"
            vectorEffect="non-scaling-stroke"
          />
        </svg>

        {/* 3-Column x 3-Row Hub Grid */}
        <div className="relative z-10 h-full w-full grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_164px_minmax(0,1fr)] xl:grid-cols-[minmax(0,1fr)_212px_minmax(0,1fr)] 2xl:grid-cols-[minmax(0,1fr)_268px_minmax(0,1fr)] lg:grid-rows-3 gap-3 xl:gap-5 items-center">
          {/* Mobile/narrow stack shows core first; desktop keeps core in col 2 spanning all 3 rows */}
          <div className="lg:col-start-2 lg:row-start-1 lg:row-span-3 flex items-center justify-center py-2 lg:py-0">
            <VoiceOrb state={assistantState} onAction={onVoiceAction} />
          </div>

          {/* Left 3 Module Cards */}
          <div className="lg:col-start-1 lg:row-start-1 flex items-center">{renderCard(leftModules[0])}</div>
          <div className="lg:col-start-1 lg:row-start-2 flex items-center">{renderCard(leftModules[1])}</div>
          <div className="lg:col-start-1 lg:row-start-3 flex items-center">{renderCard(leftModules[2])}</div>

          {/* Right 3 Module Cards */}
          <div className="lg:col-start-3 lg:row-start-1 flex items-center">{renderCard(rightModules[0])}</div>
          <div className="lg:col-start-3 lg:row-start-2 flex items-center">{renderCard(rightModules[1])}</div>
          <div className="lg:col-start-3 lg:row-start-3 flex items-center">{renderCard(rightModules[2])}</div>
        </div>
      </div>
    </div>
  );
};
