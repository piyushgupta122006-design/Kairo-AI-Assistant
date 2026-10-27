import React from 'react';
import { AssistantState } from '../types/assistant';
import { Mic, MicOff, Square, Sparkles, Activity, Radio, Cpu } from 'lucide-react';

interface VoiceOrbProps {
  state: AssistantState;
  onToggleListen: () => void;
  onInterrupt?: () => void;
}

export const VoiceOrb: React.FC<VoiceOrbProps> = ({
  state,
  onToggleListen,
  onInterrupt,
}) => {
  const isListening = state === 'LISTENING';
  const isThinking = state === 'THINKING';
  const isSpeaking = state === 'SPEAKING';

  // Dynamic Theme Configuration based on state
  const config = {
    IDLE: {
      color: '#3B82F6',
      bgGlow: 'shadow-glow-idle',
      borderColor: 'border-accent-idle/50',
      textColor: 'text-accent-idle',
      label: 'ONLINE // STANDBY',
      sublabel: 'Press Ctrl+Space or click to speak',
      badgeBg: 'bg-blue-500/10 border-blue-500/30',
      icon: Activity,
    },
    LISTENING: {
      color: '#EF4444',
      bgGlow: 'shadow-glow-listening',
      borderColor: 'border-accent-listening/80',
      textColor: 'text-accent-listening',
      label: 'AUDIO INPUT ACTIVE',
      sublabel: 'Listening to your command...',
      badgeBg: 'bg-red-500/15 border-red-500/40',
      icon: Radio,
    },
    THINKING: {
      color: '#F59E0B',
      bgGlow: 'shadow-glow-thinking',
      borderColor: 'border-accent-thinking/80',
      textColor: 'text-accent-thinking',
      label: 'NEURAL PROCESSING',
      sublabel: 'Reasoning and querying tools...',
      badgeBg: 'bg-amber-500/15 border-amber-500/40',
      icon: Cpu,
    },
    SPEAKING: {
      color: '#10B981',
      bgGlow: 'shadow-glow-speaking',
      borderColor: 'border-accent-speaking/80',
      textColor: 'text-accent-speaking',
      label: 'VOICE SYNTHESIS',
      sublabel: 'Click orb to interrupt speech',
      badgeBg: 'bg-emerald-500/15 border-emerald-500/40',
      icon: Sparkles,
    },
  }[state];

  const StateIcon = config.icon;

  const handleClick = () => {
    if (isSpeaking && onInterrupt) {
      onInterrupt();
    } else {
      onToggleListen();
    }
  };

  return (
    <div className="flex flex-col items-center justify-center p-4">
      {/* Outer Clickable Orb Container */}
      <div
        onClick={handleClick}
        className="relative group cursor-pointer flex items-center justify-center transition-transform duration-300 hover:scale-105"
        title={isSpeaking ? 'Click to interrupt' : isListening ? 'Click to stop' : 'Click to talk (Ctrl+Space)'}
      >
        {/* Outermost Expanding Ripple Wave for Listening & Speaking */}
        {(isListening || isSpeaking) && (
          <div
            className={`absolute w-44 h-44 rounded-full border opacity-40 animate-ping duration-1000 ${
              isListening ? 'border-accent-listening' : 'border-accent-speaking'
            }`}
          />
        )}

        {/* Concentric Rotating Outer Border Ring */}
        <div
          className={`w-36 h-36 rounded-full border-2 border-dashed transition-all duration-700 flex items-center justify-center ${
            config.borderColor
          } ${
            isThinking
              ? 'animate-spin border-t-accent-thinking border-r-transparent border-b-accent-thinking border-l-transparent'
              : isSpeaking
              ? 'animate-spin-slow'
              : isListening
              ? 'animate-pulse'
              : 'animate-none'
          }`}
        >
          {/* Middle Glowing Ambient Aura */}
          <div
            className={`w-28 h-28 rounded-full border transition-all duration-500 flex items-center justify-center backdrop-blur-md ${
              config.badgeBg
            } ${config.bgGlow}`}
          >
            {/* Center Core Sphere */}
            <div
              className={`w-20 h-20 rounded-full flex flex-col items-center justify-center transition-all duration-300 bg-obsidian-900/90 border ${
                config.borderColor
              }`}
            >
              {isSpeaking ? (
                /* Equalizer Wave Bars for Speaking */
                <div className="flex items-center space-x-1 h-6">
                  <span className="w-1 bg-accent-speaking rounded-full animate-bounce h-4" />
                  <span className="w-1 bg-accent-speaking rounded-full animate-bounce h-6 [animation-delay:0.15s]" />
                  <span className="w-1 bg-accent-speaking rounded-full animate-bounce h-5 [animation-delay:0.3s]" />
                  <span className="w-1 bg-accent-speaking rounded-full animate-bounce h-3 [animation-delay:0.45s]" />
                </div>
              ) : isListening ? (
                <Mic className="w-8 h-8 text-accent-listening animate-pulse" />
              ) : isThinking ? (
                <Cpu className="w-8 h-8 text-accent-thinking animate-spin" />
              ) : (
                <StateIcon className="w-8 h-8 text-accent-idle group-hover:scale-110 transition-transform" />
              )}
            </div>
          </div>
        </div>

        {/* Floating Quick Action Overlay on Hover */}
        <div className="absolute inset-0 rounded-full flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/40 backdrop-blur-xs">
          {isSpeaking ? (
            <Square className="w-6 h-6 text-red-400 fill-current" />
          ) : isListening ? (
            <MicOff className="w-6 h-6 text-red-400" />
          ) : (
            <Mic className="w-6 h-6 text-accent-idle" />
          )}
        </div>
      </div>

      {/* State Telemetry Label Under Orb */}
      <div className="mt-3 text-center flex flex-col items-center">
        <div
          className={`flex items-center space-x-1.5 px-3 py-1 rounded-full border text-[11px] font-mono font-bold tracking-wider transition-all duration-300 ${
            config.badgeBg
          } ${config.textColor}`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              isListening
                ? 'bg-accent-listening animate-ping'
                : isThinking
                ? 'bg-accent-thinking animate-spin'
                : isSpeaking
                ? 'bg-accent-speaking animate-bounce'
                : 'bg-accent-idle'
            }`}
          />
          <span>{config.label}</span>
        </div>
        <span className="text-[10px] text-hud-muted mt-1 font-mono tracking-tight">
          {config.sublabel}
        </span>
      </div>
    </div>
  );
};
