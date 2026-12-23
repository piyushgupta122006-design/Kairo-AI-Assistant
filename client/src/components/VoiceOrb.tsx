import React from 'react';
import { AssistantState } from '../types/assistant';
import { Cpu, Mic, Radio, Sparkles } from 'lucide-react';

interface VoiceOrbProps {
  state: AssistantState;
  onAction: () => void;
}

const STATE_CONFIG: Record<
  AssistantState,
  {
    coreStroke: string;
    outerStroke: string;
    nodeFill: string;
    ringBorder: string;
    innerBg: string;
    glowClass: string;
    textClass: string;
    badgeClass: string;
    dotClass: string;
    label: string;
    sublabel: string;
    ariaLabel: string;
  }
> = {
  IDLE: {
    coreStroke: '#22D3EE',
    outerStroke: '#3B82F6',
    nodeFill: '#22D3EE',
    ringBorder: 'border-neural-cyan/40',
    innerBg: 'bg-[#091526]',
    glowClass: 'shadow-glow-idle',
    textClass: 'text-neural-cyan',
    badgeClass: 'bg-cyan-500/10 border-neural-cyan/40',
    dotClass: 'bg-neural-cyan',
    label: 'STANDBY',
    sublabel: 'Click core or Ctrl+Space to speak',
    ariaLabel: 'Start listening (Ctrl+Space)',
  },
  LISTENING: {
    coreStroke: '#EF4444',
    outerStroke: '#F87171',
    nodeFill: '#EF4444',
    ringBorder: 'border-accent-listening/70',
    innerBg: 'bg-[#200E16]',
    glowClass: 'shadow-glow-listening',
    textClass: 'text-accent-listening',
    badgeClass: 'bg-red-500/15 border-accent-listening/60',
    dotClass: 'bg-accent-listening animate-pulse',
    label: 'LISTENING',
    sublabel: 'Click core or Ctrl+Space to finish',
    ariaLabel: 'Stop listening',
  },
  THINKING: {
    coreStroke: '#F59E0B',
    outerStroke: '#FBBF24',
    nodeFill: '#F59E0B',
    ringBorder: 'border-accent-thinking/70',
    innerBg: 'bg-[#1D1508]',
    glowClass: 'shadow-glow-thinking',
    textClass: 'text-accent-thinking',
    badgeClass: 'bg-amber-500/15 border-accent-thinking/60',
    dotClass: 'bg-accent-thinking animate-pulse',
    label: 'THINKING',
    sublabel: 'Processing command...',
    ariaLabel: 'Assistant is thinking',
  },
  SPEAKING: {
    coreStroke: '#10B981',
    outerStroke: '#34D399',
    nodeFill: '#10B981',
    ringBorder: 'border-accent-speaking/70',
    innerBg: 'bg-[#071D18]',
    glowClass: 'shadow-glow-speaking',
    textClass: 'text-accent-speaking',
    badgeClass: 'bg-emerald-500/15 border-accent-speaking/60',
    dotClass: 'bg-accent-speaking animate-pulse',
    label: 'SPEAKING',
    sublabel: 'Click core or Ctrl+Space to interrupt',
    ariaLabel: 'Interrupt speech',
  },
};

export const VoiceOrb: React.FC<VoiceOrbProps> = ({ state, onAction }) => {
  const isListening = state === 'LISTENING';
  const isThinking = state === 'THINKING';
  const isSpeaking = state === 'SPEAKING';
  const cfg = STATE_CONFIG[state];

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <button
        type="button"
        onClick={onAction}
        disabled={isThinking}
        aria-label={cfg.ariaLabel}
        title={cfg.sublabel}
        className={`relative flex items-center justify-center w-36 h-36 xl:w-44 xl:h-44 2xl:w-52 2xl:h-52 rounded-full transition-transform duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-neural-cyan ${
          isThinking ? 'cursor-wait' : 'cursor-pointer hover:scale-[1.03] active:scale-[0.98]'
        }`}
      >
        {/* Expanding ring for active voice states (GPU transform + opacity only) */}
        {(isListening || isSpeaking) && (
          <span
            aria-hidden="true"
            className={`absolute inset-0 rounded-full border opacity-45 animate-ping ${
              isListening ? 'border-accent-listening' : 'border-accent-speaking'
            }`}
          />
        )}

        {/* Outer dashed rotating ring */}
        <span
          aria-hidden="true"
          className={`absolute inset-1 rounded-full border border-dashed ${cfg.ringBorder} ${
            isThinking
              ? 'animate-spin'
              : isSpeaking
              ? 'animate-spin-slow'
              : 'animate-spin-reverse-slow opacity-70'
          }`}
        />

        {/* Middle concentric SVG neural core (zero SVG blur filters) */}
        <svg
          viewBox="0 0 200 200"
          className="absolute inset-2 w-[calc(100%-16px)] h-[calc(100%-16px)] pointer-events-none"
          aria-hidden="true"
        >
          <circle
            cx="100"
            cy="100"
            r="88"
            fill="none"
            stroke={cfg.outerStroke}
            strokeWidth="1"
            opacity="0.32"
          />
          <circle
            cx="100"
            cy="100"
            r="72"
            fill="none"
            stroke={cfg.coreStroke}
            strokeWidth="1.5"
            strokeDasharray="18 12"
            opacity="0.65"
          />
          {/* 6 orbital node dots */}
          <circle cx="100" cy="12" r="3" fill={cfg.nodeFill} opacity="0.9" />
          <circle cx="176" cy="56" r="2.5" fill={cfg.nodeFill} opacity="0.7" />
          <circle cx="176" cy="144" r="2.5" fill={cfg.nodeFill} opacity="0.7" />
          <circle cx="100" cy="188" r="3" fill={cfg.nodeFill} opacity="0.9" />
          <circle cx="24" cy="144" r="2.5" fill={cfg.nodeFill} opacity="0.7" />
          <circle cx="24" cy="56" r="2.5" fill={cfg.nodeFill} opacity="0.7" />
        </svg>

        {/* Solid opaque core center */}
        <span
          className={`relative z-10 w-[56%] h-[56%] rounded-full border-2 flex items-center justify-center transition-colors duration-200 ${cfg.innerBg} ${cfg.ringBorder} ${cfg.glowClass} ${
            state === 'IDLE' ? 'animate-neural-breathe' : ''
          }`}
        >
          {isSpeaking ? (
            <span className="flex items-center space-x-1 h-7" aria-hidden="true">
              <span className="w-1.5 rounded-full bg-accent-speaking animate-bounce h-4" />
              <span className="w-1.5 rounded-full bg-accent-speaking animate-bounce h-7 [animation-delay:0.12s]" />
              <span className="w-1.5 rounded-full bg-accent-speaking animate-bounce h-5 [animation-delay:0.24s]" />
              <span className="w-1.5 rounded-full bg-accent-speaking animate-bounce h-3.5 [animation-delay:0.36s]" />
            </span>
          ) : isListening ? (
            <Mic className="w-7 h-7 xl:w-8 xl:h-8 text-accent-listening animate-pulse" />
          ) : isThinking ? (
            <Cpu className="w-7 h-7 xl:w-8 xl:h-8 text-accent-thinking animate-spin" />
          ) : (
            <Radio className="w-7 h-7 xl:w-8 xl:h-8 text-neural-cyan" />
          )}
        </span>
      </button>

      {/* Compact status label below core */}
      <div className="mt-3 flex flex-col items-center text-center gap-1">
        <div
          className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded-full border font-mono text-[11px] font-bold tracking-[0.14em] ${cfg.badgeClass} ${cfg.textClass}`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${cfg.dotClass}`} />
          {isSpeaking && <Sparkles className="w-3 h-3" />}
          <span>{cfg.label}</span>
        </div>
        <span className="text-[10px] font-mono text-hud-muted px-2 leading-snug">
          {cfg.sublabel}
        </span>
      </div>
    </div>
  );
};
