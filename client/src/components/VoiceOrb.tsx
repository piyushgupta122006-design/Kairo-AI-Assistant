import React from 'react';
import { AssistantState } from '../types/assistant';

interface VoiceOrbProps {
  state: AssistantState;
  onAction: () => void;
  coreRingRef?: React.RefObject<HTMLButtonElement>;
}

const RETICLE_TICKS = Array.from({ length: 24 }, (_, idx) => {
  const deg = idx * 15;
  const rad = (deg * Math.PI) / 180;
  const isMajor = idx % 3 === 0;
  const rInner = isMajor ? 89 : 94;
  const rOuter = 100;
  return {
    deg,
    isMajor,
    x1: 110 + rInner * Math.cos(rad),
    y1: 110 + rInner * Math.sin(rad),
    x2: 110 + rOuter * Math.cos(rad),
    y2: 110 + rOuter * Math.sin(rad),
  };
});

const ORBIT_PORTS: Array<{ deg: number; side: 'left' | 'right' }> = [
  { deg: -150, side: 'left' },
  { deg: 180, side: 'left' },
  { deg: 150, side: 'left' },
  { deg: -30, side: 'right' },
  { deg: 0, side: 'right' },
  { deg: 30, side: 'right' },
];

const LEFT_HEMISPHERE_OUTLINE =
  'M 57 22 C 47 21, 38 25, 34 33 C 26 35, 22 43, 24 51 C 19 56, 19 66, 25 71 C 25 80, 32 87, 42 87 C 46 93, 53 95, 57 90 Z';
const RIGHT_HEMISPHERE_OUTLINE =
  'M 63 22 C 73 21, 82 25, 86 33 C 94 35, 98 43, 96 51 C 101 56, 101 66, 95 71 C 95 80, 88 87, 78 87 C 74 93, 67 95, 63 90 Z';

const LEFT_PATHWAYS = [
  'M 55 34 C 46 33, 40 38, 37 45',
  'M 55 49 C 45 48, 36 53, 30 60',
  'M 55 66 C 46 66, 38 71, 35 78',
  'M 37 45 L 43 58 L 35 78',
  'M 43 58 L 55 58',
];

const RIGHT_PATHWAYS = [
  'M 65 34 C 74 33, 80 38, 83 45',
  'M 65 49 C 75 48, 84 53, 90 60',
  'M 65 66 C 74 66, 82 71, 85 78',
  'M 83 45 L 77 58 L 85 78',
  'M 77 58 L 65 58',
];

const SYNAPTIC_NODES: Array<{ x: number; y: number; side: 'left' | 'right' | 'center'; r: number }> = [
  { x: 37, y: 45, side: 'left', r: 2.3 },
  { x: 30, y: 60, side: 'left', r: 2.0 },
  { x: 35, y: 78, side: 'left', r: 2.2 },
  { x: 43, y: 58, side: 'left', r: 2.5 },
  { x: 47, y: 36, side: 'left', r: 1.9 },
  { x: 46, y: 72, side: 'left', r: 1.9 },
  { x: 83, y: 45, side: 'right', r: 2.3 },
  { x: 90, y: 60, side: 'right', r: 2.0 },
  { x: 85, y: 78, side: 'right', r: 2.2 },
  { x: 77, y: 58, side: 'right', r: 2.5 },
  { x: 73, y: 36, side: 'right', r: 1.9 },
  { x: 74, y: 72, side: 'right', r: 1.9 },
  { x: 60, y: 42, side: 'center', r: 2.4 },
  { x: 60, y: 58, side: 'center', r: 2.9 },
  { x: 60, y: 74, side: 'center', r: 2.4 },
];

const STATE_CONFIG: Record<
  AssistantState,
  {
    leftColor: string;
    rightColor: string;
    centerColor: string;
    ringBorder: string;
    innerBg: string;
    glowClass: string;
    haloClass: string;
    textClass: string;
    badgeClass: string;
    dotClass: string;
    label: string;
    sublabel: string;
    ariaLabel: string;
  }
> = {
  IDLE: {
    leftColor: '#22D3EE',
    rightColor: '#A78BFA',
    centerColor: '#67E8F9',
    ringBorder: 'border-neural-cyan/50',
    innerBg: 'bg-[#071121]',
    glowClass: 'shadow-glow-idle',
    haloClass: 'neural-core-halo--idle',
    textClass: 'text-neural-cyan',
    badgeClass: 'bg-cyan-500/10 border-neural-cyan/45',
    dotClass: 'bg-neural-cyan',
    label: 'STANDBY',
    sublabel: 'Click core or Ctrl+Space to speak',
    ariaLabel: 'Start listening (Ctrl+Space)',
  },
  LISTENING: {
    leftColor: '#EF4444',
    rightColor: '#F87171',
    centerColor: '#FCA5A5',
    ringBorder: 'border-accent-listening/80',
    innerBg: 'bg-[#1F0B12]',
    glowClass: 'shadow-glow-listening',
    haloClass: 'neural-core-halo--listening',
    textClass: 'text-accent-listening',
    badgeClass: 'bg-red-500/15 border-accent-listening/65',
    dotClass: 'bg-accent-listening animate-pulse',
    label: 'LISTENING',
    sublabel: 'Click core or Ctrl+Space to finish',
    ariaLabel: 'Stop listening',
  },
  THINKING: {
    leftColor: '#F59E0B',
    rightColor: '#FBBF24',
    centerColor: '#FDE68A',
    ringBorder: 'border-accent-thinking/80',
    innerBg: 'bg-[#1B1306]',
    glowClass: 'shadow-glow-thinking',
    haloClass: 'neural-core-halo--thinking',
    textClass: 'text-accent-thinking',
    badgeClass: 'bg-amber-500/15 border-accent-thinking/65',
    dotClass: 'bg-accent-thinking animate-pulse',
    label: 'THINKING',
    sublabel: 'Processing command...',
    ariaLabel: 'Assistant is thinking',
  },
  SPEAKING: {
    leftColor: '#10B981',
    rightColor: '#34D399',
    centerColor: '#A7F3D0',
    ringBorder: 'border-accent-speaking/80',
    innerBg: 'bg-[#061B15]',
    glowClass: 'shadow-glow-speaking',
    haloClass: 'neural-core-halo--speaking',
    textClass: 'text-accent-speaking',
    badgeClass: 'bg-emerald-500/15 border-accent-speaking/65',
    dotClass: 'bg-accent-speaking animate-pulse',
    label: 'SPEAKING',
    sublabel: 'Click core or Ctrl+Space to interrupt',
    ariaLabel: 'Interrupt speech',
  },
};

export const VoiceOrb: React.FC<VoiceOrbProps> = ({ state, onAction, coreRingRef }) => {
  const isListening = state === 'LISTENING';
  const isThinking = state === 'THINKING';
  const isSpeaking = state === 'SPEAKING';
  const cfg = STATE_CONFIG[state];

  const renderHemisphere = (outline: string, pathways: string[], color: string) => (
    <g>
      {/* Layered vector glow strokes (wide soft halo + mid glow + crisp inner core) */}
      <path d={outline} fill={color} fillOpacity="0.06" stroke={color} strokeWidth="6.5" strokeOpacity="0.15" />
      <path d={outline} fill="none" stroke={color} strokeWidth="3" strokeOpacity="0.38" />
      <path d={outline} fill="none" stroke={color} strokeWidth="1.5" strokeOpacity="0.95" />
      {pathways.map((d) => (
        <g key={d}>
          <path d={d} fill="none" stroke={color} strokeWidth="2.8" strokeOpacity="0.22" strokeLinecap="round" />
          <path d={d} fill="none" stroke={color} strokeWidth="1.15" strokeOpacity="0.85" strokeLinecap="round" />
        </g>
      ))}
    </g>
  );

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <div className="relative flex items-center justify-center">
        {/* Static CSS radial ambient halo */}
        <span aria-hidden="true" className={`neural-core-halo ${cfg.haloClass}`} />

        <button
          ref={coreRingRef}
          type="button"
          onClick={onAction}
          disabled={isThinking}
          aria-label={cfg.ariaLabel}
          title={cfg.sublabel}
          className={`relative flex items-center justify-center w-40 h-40 xl:w-48 xl:h-48 2xl:w-56 2xl:h-56 rounded-full transition-transform duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-neural-cyan ${
            isThinking ? 'cursor-wait' : 'cursor-pointer hover:scale-[1.03] active:scale-[0.98]'
          }`}
        >
          {/* Expanding ring for active voice states (transform + opacity only) */}
          {(isListening || isSpeaking) && (
            <span
              aria-hidden="true"
              className={`absolute inset-1 rounded-full border opacity-45 animate-ping ${
                isListening ? 'border-accent-listening' : 'border-accent-speaking'
              }`}
            />
          )}

          {/* Outer rotating segmented HUD arc */}
          <svg
            viewBox="0 0 220 220"
            className={`absolute inset-0 w-full h-full pointer-events-none ${
              isThinking
                ? 'animate-spin'
                : isSpeaking
                ? 'animate-spin-slow'
                : 'animate-spin-reverse-slow'
            }`}
            aria-hidden="true"
          >
            <circle
              cx="110"
              cy="110"
              r="102"
              fill="none"
              stroke={cfg.leftColor}
              strokeWidth="1.2"
              strokeDasharray="34 22 8 22"
              strokeOpacity="0.6"
            />
            <circle
              cx="110"
              cy="110"
              r="82"
              fill="none"
              stroke={cfg.rightColor}
              strokeWidth="1.25"
              strokeDasharray="16 14"
              strokeOpacity="0.58"
            />
          </svg>

          {/* Static precision HUD reticle with 24 radial ticks & 6 trace anchor ports */}
          <svg
            viewBox="0 0 220 220"
            className="absolute inset-0 w-full h-full pointer-events-none"
            aria-hidden="true"
          >
            <circle
              cx="110"
              cy="110"
              r="106"
              fill="none"
              stroke={cfg.leftColor}
              strokeWidth="1"
              strokeOpacity="0.22"
            />
            <circle
              cx="110"
              cy="110"
              r="76"
              fill="none"
              stroke={cfg.rightColor}
              strokeWidth="0.9"
              strokeOpacity="0.26"
            />

            {RETICLE_TICKS.map((tick) => {
              const isLeft = Math.cos((tick.deg * Math.PI) / 180) <= 0;
              const stroke = isLeft ? cfg.leftColor : cfg.rightColor;
              return (
                <line
                  key={tick.deg}
                  x1={tick.x1}
                  y1={tick.y1}
                  x2={tick.x2}
                  y2={tick.y2}
                  stroke={stroke}
                  strokeWidth={tick.isMajor ? 1.6 : 1}
                  strokeOpacity={tick.isMajor ? 0.72 : 0.34}
                  strokeLinecap="round"
                />
              );
            })}

            {ORBIT_PORTS.map((port) => {
              const rad = (port.deg * Math.PI) / 180;
              const cx = 110 + 106 * Math.cos(rad);
              const cy = 110 + 106 * Math.sin(rad);
              const color = port.side === 'left' ? cfg.leftColor : cfg.rightColor;
              return (
                <g key={port.deg}>
                  <circle cx={cx} cy={cy} r="5.5" fill={color} fillOpacity="0.22" className="neural-port-dot" />
                  <circle cx={cx} cy={cy} r="2.6" fill={color} fillOpacity="0.95" className="neural-port-dot" />
                </g>
              );
            })}
          </svg>

          {/* Solid opaque inner core disc containing custom multi-layer Neural Brain Core */}
          <span
            className={`relative z-10 w-[63%] h-[63%] rounded-full border-2 flex items-center justify-center transition-colors duration-200 shadow-[inset_0_1px_0_rgba(255,255,255,0.14)] ${cfg.innerBg} ${cfg.ringBorder} ${cfg.glowClass} ${
              state === 'IDLE' || isSpeaking ? 'animate-neural-breathe' : isListening ? 'animate-hud-pulse' : ''
            }`}
          >
            <svg
              viewBox="0 0 120 120"
              className="w-[82%] h-[82%] pointer-events-none"
              aria-hidden="true"
            >
              {/* Central corpus callosum bridge & energy spine */}
              <path d="M 60 28 L 60 88" stroke={cfg.centerColor} strokeWidth="3.5" strokeOpacity="0.18" strokeLinecap="round" />
              <path d="M 60 28 L 60 88" stroke={cfg.centerColor} strokeWidth="1.2" strokeOpacity="0.85" strokeLinecap="round" />
              <path d="M 55 42 L 65 42 M 55 58 L 65 58 M 55 74 L 65 74" stroke={cfg.centerColor} strokeWidth="1.2" strokeOpacity="0.72" strokeLinecap="round" />

              {renderHemisphere(LEFT_HEMISPHERE_OUTLINE, LEFT_PATHWAYS, cfg.leftColor)}
              {renderHemisphere(RIGHT_HEMISPHERE_OUTLINE, RIGHT_PATHWAYS, cfg.rightColor)}

              {/* Glowing synaptic node dots */}
              {SYNAPTIC_NODES.map((node, idx) => {
                const color =
                  node.side === 'left'
                    ? cfg.leftColor
                    : node.side === 'right'
                    ? cfg.rightColor
                    : cfg.centerColor;
                return (
                  <g key={idx}>
                    <circle cx={node.x} cy={node.y} r={node.r + 2.2} fill={color} fillOpacity="0.24" />
                    <circle cx={node.x} cy={node.y} r={node.r} fill={color} fillOpacity="0.98" />
                  </g>
                );
              })}
            </svg>
          </span>
        </button>
      </div>

      {/* Compact state badge below core */}
      <div className="mt-2.5 flex flex-col items-center text-center gap-1">
        <div
          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border font-mono text-[11px] font-bold tracking-[0.14em] ${cfg.badgeClass} ${cfg.textClass}`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${cfg.dotClass}`} />
          <span>{cfg.label}</span>
          {isSpeaking && (
            <span className="inline-flex items-end gap-0.5 h-3 ml-0.5" aria-hidden="true">
              <span className="w-0.5 h-2 rounded-full bg-accent-speaking animate-bounce" />
              <span className="w-0.5 h-3 rounded-full bg-accent-speaking animate-bounce [animation-delay:0.12s]" />
              <span className="w-0.5 h-1.5 rounded-full bg-accent-speaking animate-bounce [animation-delay:0.24s]" />
            </span>
          )}
        </div>
        <span className="text-[10px] font-mono text-hud-muted px-2 leading-snug">
          {cfg.sublabel}
        </span>
      </div>
    </div>
  );
};
