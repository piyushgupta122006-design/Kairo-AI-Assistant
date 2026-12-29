import React, { useCallback, useEffect, useRef, useState } from 'react';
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

export type ModulePulseMap = Partial<
  Record<ModuleId, { status: 'success' | 'error'; token: number }>
>;

interface NeuralHubStageProps {
  assistantState: AssistantState;
  modulePulses: ModulePulseMap;
  activeContext: DocumentContext;
  hasDueAlerts: boolean;
  onVoiceAction: () => void;
  onPrefillPrompt: (prompt: string) => void;
  onOpenView: (view: 'tools' | 'docs' | 'activity') => void;
}

type TraceVisualState = 'idle' | 'active' | 'loaded' | 'listening' | 'speaking' | 'alert' | 'error';

interface ModuleCardConfig {
  id: ModuleId;
  title: string;
  subtitle: string;
  subtitleTitle?: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
  side: 'left' | 'right';
  coreAngleDeg: number;
  onClick: () => void;
  badge: string;
  visualState: TraceVisualState;
}

interface TraceSegment {
  id: ModuleId;
  d: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

interface TraceGeometry {
  width: number;
  height: number;
  segments: TraceSegment[];
}

const PORT_RADIUS_RATIO = 106 / 110;

const SIDE_COLORS: Record<'left' | 'right', { base: string; active: string; flow: string }> = {
  left: {
    base: '#22D3EE',
    active: '#38BDF8',
    flow: '#CFFAFE',
  },
  right: {
    base: '#A78BFA',
    active: '#C084FC',
    flow: '#F3E8FF',
  },
};

const getVisualStyle = (visualState: TraceVisualState, side: 'left' | 'right') => {
  const palette = SIDE_COLORS[side];
  switch (visualState) {
    case 'listening':
      return {
        stroke: '#EF4444',
        flowStroke: '#FEE2E2',
        cardBorder: 'border-accent-listening/80 shadow-glow-listening',
        iconBox: 'bg-red-500/15 border-accent-listening/65',
        iconText: 'text-accent-listening',
        badge: 'bg-red-500/15 text-red-300 border-accent-listening/55',
        haloOpacity: 0.25,
        midOpacity: 0.54,
        coreOpacity: 0.98,
        haloWidth: 9,
        midWidth: 3.6,
        coreWidth: 2.2,
        isAnimated: true,
        isElevated: true,
      };
    case 'error':
      return {
        stroke: '#EF4444',
        flowStroke: '#FEE2E2',
        cardBorder: 'border-accent-listening/80 shadow-glow-listening',
        iconBox: 'bg-red-500/15 border-accent-listening/65',
        iconText: 'text-accent-listening',
        badge: 'bg-red-500/15 text-red-300 border-accent-listening/55',
        haloOpacity: 0.25,
        midOpacity: 0.54,
        coreOpacity: 0.98,
        haloWidth: 9,
        midWidth: 3.6,
        coreWidth: 2.2,
        isAnimated: true,
        isElevated: true,
      };
    case 'alert':
      return {
        stroke: '#F59E0B',
        flowStroke: '#FEF3C7',
        cardBorder: 'border-accent-thinking/80 shadow-glow-thinking',
        iconBox: 'bg-amber-500/15 border-accent-thinking/65',
        iconText: 'text-accent-thinking',
        badge: 'bg-amber-500/15 text-amber-300 border-accent-thinking/55',
        haloOpacity: 0.24,
        midOpacity: 0.52,
        coreOpacity: 0.98,
        haloWidth: 9,
        midWidth: 3.5,
        coreWidth: 2.2,
        isAnimated: true,
        isElevated: true,
      };
    case 'speaking':
      return {
        stroke: '#10B981',
        flowStroke: '#D1FAE5',
        cardBorder: 'border-accent-speaking/80 shadow-glow-speaking',
        iconBox: 'bg-emerald-500/15 border-accent-speaking/65',
        iconText: 'text-accent-speaking',
        badge: 'bg-emerald-500/15 text-emerald-300 border-accent-speaking/55',
        haloOpacity: 0.25,
        midOpacity: 0.54,
        coreOpacity: 0.98,
        haloWidth: 9,
        midWidth: 3.6,
        coreWidth: 2.2,
        isAnimated: true,
        isElevated: true,
      };
    case 'active':
      return {
        stroke: palette.active,
        flowStroke: palette.flow,
        cardBorder:
          side === 'left'
            ? 'border-neural-cyan/85 shadow-glow-idle'
            : 'border-neural-violet/85 shadow-[0_0_24px_rgba(167,139,250,0.38)]',
        iconBox:
          side === 'left'
            ? 'bg-cyan-500/20 border-neural-cyan/70'
            : 'bg-violet-500/20 border-neural-violet/70',
        iconText: side === 'left' ? 'text-cyan-300' : 'text-violet-300',
        badge:
          side === 'left'
            ? 'bg-cyan-500/20 text-cyan-200 border-neural-cyan/55'
            : 'bg-violet-500/20 text-violet-200 border-violet-400/55',
        haloOpacity: 0.24,
        midOpacity: 0.52,
        coreOpacity: 0.98,
        haloWidth: 9,
        midWidth: 3.5,
        coreWidth: 2.2,
        isAnimated: true,
        isElevated: true,
      };
    case 'loaded':
      return {
        stroke: palette.active,
        flowStroke: palette.flow,
        cardBorder:
          side === 'left'
            ? 'border-neural-cyan/60 shadow-[0_0_16px_rgba(34,211,238,0.2)]'
            : 'border-violet-400/65 shadow-[0_0_16px_rgba(167,139,250,0.24)]',
        iconBox:
          side === 'left'
            ? 'bg-cyan-500/15 border-neural-cyan/55'
            : 'bg-violet-500/15 border-violet-400/60',
        iconText: side === 'left' ? 'text-neural-cyan' : 'text-violet-300',
        badge:
          side === 'left'
            ? 'bg-cyan-500/15 text-neural-cyan border-neural-cyan/45'
            : 'bg-violet-500/15 text-violet-200 border-violet-400/50',
        haloOpacity: 0.19,
        midOpacity: 0.4,
        coreOpacity: 0.9,
        haloWidth: 7.5,
        midWidth: 3,
        coreWidth: 1.8,
        isAnimated: false,
        isElevated: true,
      };
    case 'idle':
    default:
      return {
        stroke: palette.base,
        flowStroke: palette.flow,
        cardBorder:
          side === 'left'
            ? 'border-cyan-400/25 hover:border-neural-cyan/60'
            : 'border-violet-400/25 hover:border-violet-400/65',
        iconBox:
          side === 'left'
            ? 'bg-cyan-500/10 border-neural-cyan/35'
            : 'bg-violet-500/10 border-violet-400/35',
        iconText: side === 'left' ? 'text-neural-cyan' : 'text-violet-300',
        badge:
          side === 'left'
            ? 'bg-cyan-500/8 text-cyan-300/85 border-cyan-400/25'
            : 'bg-violet-500/8 text-violet-300/85 border-violet-400/25',
        haloOpacity: 0.14,
        midOpacity: 0.30,
        coreOpacity: 0.78,
        haloWidth: 6,
        midWidth: 2.5,
        coreWidth: 1.4,
        isAnimated: false,
        isElevated: false,
      };
  }
};

const MODULE_META: Array<{ id: ModuleId; side: 'left' | 'right'; coreAngleDeg: number }> = [
  { id: 'voice', side: 'left', coreAngleDeg: -150 },
  { id: 'vision', side: 'left', coreAngleDeg: 180 },
  { id: 'search', side: 'left', coreAngleDeg: 150 },
  { id: 'os', side: 'right', coreAngleDeg: -30 },
  { id: 'docs', side: 'right', coreAngleDeg: 0 },
  { id: 'health', side: 'right', coreAngleDeg: 30 },
];

export const NeuralHubStage: React.FC<NeuralHubStageProps> = ({
  assistantState,
  modulePulses,
  activeContext,
  hasDueAlerts,
  onVoiceAction,
  onPrefillPrompt,
  onOpenView,
}) => {
  const stageRef = useRef<HTMLDivElement>(null);
  const coreRingRef = useRef<HTMLButtonElement>(null);
  const cardRefs = useRef<Partial<Record<ModuleId, HTMLButtonElement | null>>>({});
  const rafIdRef = useRef<number | null>(null);
  const [geometry, setGeometry] = useState<TraceGeometry | null>(null);

  const measureTraces = useCallback(() => {
    const stageEl = stageRef.current;
    const coreEl = coreRingRef.current;
    if (!stageEl || !coreEl || window.innerWidth < 1024) {
      setGeometry((prev) => (prev === null ? prev : null));
      return;
    }

    const stageRect = stageEl.getBoundingClientRect();
    const coreRect = coreEl.getBoundingClientRect();
    if (stageRect.width < 10 || stageRect.height < 10 || coreRect.width < 10) {
      return;
    }

    const cx = coreRect.left + coreRect.width / 2 - stageRect.left;
    const cy = coreRect.top + coreRect.height / 2 - stageRect.top;
    const r = (coreRect.width / 2) * PORT_RADIUS_RATIO;

    const segments: TraceSegment[] = [];
    for (const meta of MODULE_META) {
      const cardEl = cardRefs.current[meta.id];
      if (!cardEl) continue;

      const cardRect = cardEl.getBoundingClientRect();
      const x1 =
        meta.side === 'left'
          ? cardRect.right - stageRect.left
          : cardRect.left - stageRect.left;
      const y1 = cardRect.top + cardRect.height / 2 - stageRect.top;

      const rad = (meta.coreAngleDeg * Math.PI) / 180;
      const x2 = cx + r * Math.cos(rad);
      const y2 = cy + r * Math.sin(rad);

      const dx = x2 - x1;
      const c1x = x1 + dx * 0.48;
      const c2x = x2 - dx * 0.42;
      const d = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${c1x.toFixed(1)} ${y1.toFixed(1)}, ${c2x.toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;

      segments.push({ id: meta.id, d, x1, y1, x2, y2 });
    }

    const nextWidth = Math.round(stageRect.width);
    const nextHeight = Math.round(stageRect.height);

    setGeometry((prev) => {
      if (
        prev &&
        Math.abs(prev.width - nextWidth) < 1 &&
        Math.abs(prev.height - nextHeight) < 1 &&
        prev.segments.length === segments.length &&
        prev.segments.every(
          (seg, i) =>
            seg.id === segments[i].id &&
            Math.abs(seg.x1 - segments[i].x1) < 0.5 &&
            Math.abs(seg.y1 - segments[i].y1) < 0.5 &&
            Math.abs(seg.x2 - segments[i].x2) < 0.5 &&
            Math.abs(seg.y2 - segments[i].y2) < 0.5
        )
      ) {
        return prev;
      }
      return { width: nextWidth, height: nextHeight, segments };
    });
  }, []);

  useEffect(() => {
    const scheduleMeasure = () => {
      if (rafIdRef.current !== null) return;
      rafIdRef.current = requestAnimationFrame(() => {
        rafIdRef.current = null;
        measureTraces();
      });
    };

    scheduleMeasure();

    const observer = new ResizeObserver(scheduleMeasure);
    if (stageRef.current) observer.observe(stageRef.current);
    if (coreRingRef.current) observer.observe(coreRingRef.current);
    window.addEventListener('resize', scheduleMeasure);

    return () => {
      observer.disconnect();
      window.removeEventListener('resize', scheduleMeasure);
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
    };
  }, [measureTraces]);

  const pulseStateFor = (id: ModuleId): TraceVisualState => {
    const pulse = modulePulses[id];
    if (!pulse) return 'idle';
    return pulse.status === 'error' ? 'error' : 'active';
  };

  const voiceVisualState: TraceVisualState =
    assistantState === 'LISTENING'
      ? 'listening'
      : assistantState === 'SPEAKING'
      ? 'speaking'
      : 'idle';

  const visionVisualState = pulseStateFor('vision');
  const searchVisualState = pulseStateFor('search');
  const osVisualState = pulseStateFor('os');

  const docsPulse = modulePulses.docs;
  const docsVisualState: TraceVisualState = docsPulse
    ? docsPulse.status === 'error'
      ? 'error'
      : 'active'
    : activeContext.active
    ? 'loaded'
    : 'idle';

  const healthPulse = modulePulses.health;
  const healthVisualState: TraceVisualState =
    healthPulse?.status === 'error'
      ? 'error'
      : hasDueAlerts
      ? 'alert'
      : healthPulse
      ? 'active'
      : 'idle';

  const badgeForState = (state: TraceVisualState): string => {
    switch (state) {
      case 'listening':
        return 'LISTENING';
      case 'speaking':
        return 'SPEAKING';
      case 'active':
        return 'ACTIVE';
      case 'loaded':
        return 'LOADED';
      case 'alert':
        return 'ALERT';
      case 'error':
        return 'ERROR';
      case 'idle':
      default:
        return 'READY';
    }
  };

  const modules: ModuleCardConfig[] = [
    // Left 3 Nodes (Input / Perception / Knowledge)
    {
      id: 'voice',
      title: 'Voice & Barge-In',
      subtitle: 'Whisper + SAPI5',
      hint:
        assistantState === 'LISTENING'
          ? 'Stop listening'
          : assistantState === 'SPEAKING'
          ? 'Interrupt speech'
          : 'Toggle mic',
      icon: Mic,
      side: 'left',
      coreAngleDeg: -150,
      onClick: onVoiceAction,
      visualState: voiceVisualState,
      badge: badgeForState(voiceVisualState),
    },
    {
      id: 'vision',
      title: 'Screen Vision',
      subtitle: 'qwen3.8-27b',
      hint: 'Prefill prompt',
      icon: Eye,
      side: 'left',
      coreAngleDeg: 180,
      onClick: () => onPrefillPrompt('What is on my screen?'),
      visualState: visionVisualState,
      badge: badgeForState(visionVisualState),
    },
    {
      id: 'search',
      title: 'Web Search',
      subtitle: 'ddgs',
      hint: 'Prefill search',
      icon: Globe,
      side: 'left',
      coreAngleDeg: 150,
      onClick: () => onPrefillPrompt('Search '),
      visualState: searchVisualState,
      badge: badgeForState(searchVisualState),
    },
    // Right 3 Nodes (Action / Context / Autonomy)
    {
      id: 'os',
      title: 'OS Automation',
      subtitle: 'Volume / Lock / Apps',
      hint: 'Open Tools',
      icon: Terminal,
      side: 'right',
      coreAngleDeg: -30,
      onClick: () => onOpenView('tools'),
      visualState: osVisualState,
      badge: badgeForState(osVisualState),
    },
    {
      id: 'docs',
      title: 'Document Reader',
      subtitle:
        activeContext.active && activeContext.filename
          ? activeContext.filename
          : 'PDF / DOCX / Code',
      subtitleTitle:
        activeContext.active && activeContext.filename
          ? `${activeContext.filename} (${activeContext.char_count.toLocaleString()} chars)`
          : undefined,
      hint: 'Open Docs',
      icon: FileText,
      side: 'right',
      coreAngleDeg: 0,
      onClick: () => onOpenView('docs'),
      visualState: docsVisualState,
      badge: badgeForState(docsVisualState),
    },
    {
      id: 'health',
      title: 'Reminders & Health',
      subtitle: 'APScheduler + psutil',
      hint: 'Open Activity',
      icon: Bell,
      side: 'right',
      coreAngleDeg: 30,
      onClick: () => onOpenView('activity'),
      visualState: healthVisualState,
      badge: badgeForState(healthVisualState),
    },
  ];

  const moduleById = new Map<ModuleId, ModuleCardConfig>(
    modules.map((m) => [m.id, m])
  );
  const leftModules = modules.filter((m) => m.side === 'left');
  const rightModules = modules.filter((m) => m.side === 'right');

  const renderCard = (mod: ModuleCardConfig) => {
    const Icon = mod.icon;
    const style = getVisualStyle(mod.visualState, mod.side);
    return (
      <button
        key={mod.id}
        ref={(el) => {
          cardRefs.current[mod.id] = el;
        }}
        type="button"
        onClick={mod.onClick}
        className={`neural-node-card relative z-10 w-full text-left rounded-xl px-3 py-2.5 xl:px-3.5 xl:py-3 flex flex-col gap-1.5 focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${style.cardBorder}`}
      >
        <div className="flex items-center justify-between gap-2 min-w-0">
          <span
            className={`w-7 h-7 xl:w-8 xl:h-8 rounded-lg border flex items-center justify-center shrink-0 transition-colors ${style.iconBox}`}
          >
            <Icon className={`w-3.5 h-3.5 xl:w-4 xl:h-4 ${style.iconText}`} />
          </span>

          <span
            className={`px-1.5 py-0.5 rounded border font-mono text-[9px] font-semibold tracking-wider shrink-0 ${style.badge}`}
          >
            {mod.badge}
          </span>
        </div>

        <div className="min-w-0">
          <div className="text-xs xl:text-[13px] font-semibold text-hud-primary leading-tight truncate">
            {mod.title}
          </div>
          <div
            className="text-[10px] font-mono text-hud-muted mt-0.5 truncate"
            title={mod.subtitleTitle}
          >
            {mod.subtitle}
          </div>
        </div>

        <div className="flex items-center justify-between text-[10px] font-mono text-hud-dim pt-1 border-t border-white/[0.06]">
          <span className="truncate">{mod.hint}</span>
          <span aria-hidden="true" className={style.iconText}>
            →
          </span>
        </div>
      </button>
    );
  };

  return (
    <div className="h-full w-full min-h-0 min-w-0 flex items-center justify-center p-3 lg:p-4 xl:p-5 overflow-y-auto lg:overflow-hidden">
      {/* Shared wrapper locks pixel-space SVG traces strictly to card edges and core ring */}
      <div ref={stageRef} className="relative w-full h-full max-h-[580px] min-h-0">
        {/* Dual-Fiber Vector Trace Layer (skipped on <1024px stacked layout) */}
        {geometry && geometry.width > 0 && geometry.height > 0 && (
          <svg
            viewBox={`0 0 ${geometry.width} ${geometry.height}`}
            aria-hidden="true"
            className="hidden lg:block pointer-events-none absolute inset-0 w-full h-full z-0"
          >
            {geometry.segments.map((seg) => {
              const mod = moduleById.get(seg.id);
              if (!mod) return null;
              const style = getVisualStyle(mod.visualState, mod.side);
              const portHaloR = style.isElevated ? 6.5 : 5;
              const portCoreR = style.isElevated ? 3 : 2.3;
              const portHaloOpacity = style.isElevated ? 0.34 : 0.22;

              return (
                <g key={seg.id}>
                  {/* Outer wide low-opacity neon halo stroke */}
                  <path
                    d={seg.d}
                    fill="none"
                    stroke={style.stroke}
                    strokeWidth={style.haloWidth}
                    strokeOpacity={style.haloOpacity}
                    strokeLinecap="round"
                    className="neural-trace-stroke"
                  />
                  {/* Mid glow fiber stroke */}
                  <path
                    d={seg.d}
                    fill="none"
                    stroke={style.stroke}
                    strokeWidth={style.midWidth}
                    strokeOpacity={style.midOpacity}
                    strokeLinecap="round"
                    className="neural-trace-stroke"
                  />
                  {/* Sharp bright inner core stroke */}
                  <path
                    d={seg.d}
                    fill="none"
                    stroke={style.stroke}
                    strokeWidth={style.coreWidth}
                    strokeOpacity={style.coreOpacity}
                    strokeLinecap="round"
                    className="neural-trace-stroke"
                  />
                  {/* Animated energy flow pulse overlay (active/alert/error/voice states only) */}
                  {style.isAnimated && (
                    <path
                      d={seg.d}
                      fill="none"
                      stroke={style.flowStroke}
                      strokeWidth={2.2}
                      strokeOpacity={0.95}
                      strokeDasharray="10 38"
                      strokeLinecap="round"
                      className="animate-trace-flow"
                    />
                  )}
                  {/* Card-edge anchor port dot */}
                  <circle
                    cx={seg.x1}
                    cy={seg.y1}
                    r={portHaloR}
                    fill={style.stroke}
                    fillOpacity={portHaloOpacity}
                    className="neural-port-dot"
                  />
                  <circle
                    cx={seg.x1}
                    cy={seg.y1}
                    r={portCoreR}
                    fill={style.stroke}
                    fillOpacity={0.98}
                    className="neural-port-dot"
                  />
                  {/* Central core-ring anchor port dot */}
                  <circle
                    cx={seg.x2}
                    cy={seg.y2}
                    r={portHaloR}
                    fill={style.stroke}
                    fillOpacity={portHaloOpacity}
                    className="neural-port-dot"
                  />
                  <circle
                    cx={seg.x2}
                    cy={seg.y2}
                    r={portCoreR}
                    fill={style.stroke}
                    fillOpacity={0.98}
                    className="neural-port-dot"
                  />
                </g>
              );
            })}
          </svg>
        )}

        {/* 3-Column x 3-Row Hub Grid */}
        <div className="relative z-10 h-full w-full grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_188px_minmax(0,1fr)] xl:grid-cols-[minmax(0,1fr)_224px_minmax(0,1fr)] 2xl:grid-cols-[minmax(0,1fr)_272px_minmax(0,1fr)] lg:grid-rows-3 gap-3 lg:gap-4 xl:gap-5 items-center">
          {/* Mobile/narrow stack shows core first; desktop keeps core centered across all 3 rows */}
          <div className="lg:col-start-2 lg:row-start-1 lg:row-span-3 flex items-center justify-center py-2 lg:py-0">
            <VoiceOrb state={assistantState} onAction={onVoiceAction} coreRingRef={coreRingRef} />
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
