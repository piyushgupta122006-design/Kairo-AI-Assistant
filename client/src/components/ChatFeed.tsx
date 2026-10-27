import React, { useEffect, useRef } from 'react';
import { TranscriptItem, ToolExecutionItem } from '../types/assistant';
import { Radio, Trash2, Terminal } from 'lucide-react';

interface ChatFeedProps {
  transcripts: TranscriptItem[];
  toolExecutions?: ToolExecutionItem[];
  onClearHistory: () => void;
}

export const ChatFeed: React.FC<ChatFeedProps> = ({
  transcripts,
  toolExecutions = [],
  onClearHistory,
}) => {
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // Auto-scroll to latest message on transcript change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [transcripts]);

  return (
    <div className="flex flex-col h-full overflow-hidden hud-glass rounded-xl p-4 border border-surface-border">
      {/* Feed Header */}
      <div className="flex items-center justify-between pb-3 mb-2 border-b border-surface-border shrink-0">
        <div className="flex items-center space-x-2">
          <Radio className="w-4 h-4 text-accent-speaking animate-pulse" />
          <span className="text-xs font-mono font-bold tracking-wider text-hud-primary">
            STREAMING TRANSCRIPTS
          </span>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-surface-card border border-surface-border text-hud-muted">
            {transcripts.length} msgs
          </span>
          {toolExecutions.length > 0 && (
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-accent-idle/15 border border-accent-idle/30 text-accent-idle">
              {toolExecutions.length} tools
            </span>
          )}
        </div>

        {transcripts.length > 0 && (
          <button
            onClick={onClearHistory}
            className="flex items-center space-x-1 text-[11px] font-mono text-hud-muted hover:text-white px-2 py-1 rounded bg-black/40 hover:bg-white/10 border border-surface-border transition-colors"
            title="Clear active transcript history"
          >
            <Trash2 className="w-3 h-3 text-red-400" />
            <span>Clear</span>
          </button>
        )}
      </div>

      {/* Strict Non-Window-Scrolling Scrollable Message Container */}
      <div className="flex-1 min-h-0 overflow-y-auto space-y-3.5 pr-1.5 font-sans">
        {transcripts.length === 0 ? (
          /* Tactical Empty State */
          <div className="h-full flex flex-col items-center justify-center text-center p-6 space-y-3 select-none">
            <div className="w-12 h-12 rounded-xl bg-surface-card border border-surface-border flex items-center justify-center text-accent-idle">
              <Terminal className="w-6 h-6 opacity-60" />
            </div>
            <div>
              <p className="text-xs font-mono font-semibold text-hud-primary tracking-wide">
                SYSTEM STANDBY // NO ACTIVE TRANSCRIPTS
              </p>
              <p className="text-[11px] text-hud-muted mt-0.5">
                Press <span className="font-mono text-accent-idle font-bold">Ctrl+Space</span> to speak or enter a command below.
              </p>
            </div>

            {/* Quick Command Suggestion Pills */}
            <div className="pt-2 flex flex-wrap justify-center gap-1.5 max-w-sm">
              <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-black/40 border border-surface-border text-hud-muted">
                &quot;Set volume to 50%&quot;
              </span>
              <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-black/40 border border-surface-border text-hud-muted">
                &quot;Take a screenshot&quot;
              </span>
              <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-black/40 border border-surface-border text-hud-muted">
                &quot;Remind me in 10 minutes&quot;
              </span>
            </div>
          </div>
        ) : (
          /* Live Transcript Messages */
          transcripts.map((item) => {
            const isUser = item.role === 'user';
            return (
              <div
                key={item.id}
                className={`flex flex-col ${isUser ? 'items-end' : 'items-start'} transition-all`}
              >
                {/* Role Pill & Timestamp */}
                <div className="flex items-center space-x-1.5 mb-1 text-[10px] font-mono text-hud-dim px-1">
                  <span
                    className={`font-bold tracking-wider ${
                      isUser ? 'text-accent-idle' : 'text-accent-speaking'
                    }`}
                  >
                    {isUser ? 'USER' : 'KAIRO'}
                  </span>
                  <span>•</span>
                  <span>{item.timestamp}</span>
                </div>

                {/* Message Bubble */}
                <div
                  className={`rounded-2xl px-4 py-2.5 text-xs md:text-sm leading-relaxed max-w-[85%] break-words shadow-sm ${
                    isUser
                      ? 'bg-accent-idle/20 text-blue-100 border border-blue-500/30 rounded-tr-xs'
                      : 'bg-black/60 text-emerald-100 border border-emerald-500/30 font-mono text-[13px] rounded-tl-xs'
                  }`}
                >
                  {item.text}
                </div>
              </div>
            );
          })
        )}
        <div ref={messagesEndRef} />
      </div>
    </div>
  );
};
