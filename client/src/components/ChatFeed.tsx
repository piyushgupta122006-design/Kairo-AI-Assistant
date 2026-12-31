import React, { useEffect, useMemo, useRef } from 'react';
import { ToolExecutionItem, TranscriptItem } from '../types/assistant';
import {
  AlertTriangle,
  CheckCircle2,
  PanelRightClose,
  Radio,
  Terminal,
  Trash2,
} from 'lucide-react';

interface ChatFeedProps {
  transcripts: TranscriptItem[];
  toolExecutions?: ToolExecutionItem[];
  onClearHistory: () => void;
  onQuickPrompt?: (text: string) => void;
  onOpenActivity?: () => void;
  onCollapse?: () => void;
}

const SUGGESTION_PROMPTS = [
  'Set volume to 50%',
  'Take a screenshot',
  'What is on my screen?',
];

export const ChatFeed: React.FC<ChatFeedProps> = ({
  transcripts,
  toolExecutions = [],
  onClearHistory,
  onQuickPrompt,
  onOpenActivity,
  onCollapse,
}) => {
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [transcripts]);

  const groupedTools = useMemo(() => {
    const map = new Map<string, { latest: ToolExecutionItem; count: number; errorCount: number }>();
    for (let i = toolExecutions.length - 1; i >= 0; i -= 1) {
      const exec = toolExecutions[i];
      const existing = map.get(exec.tool);
      if (existing) {
        existing.count += 1;
        if (exec.status === 'error') existing.errorCount += 1;
      } else {
        map.set(exec.tool, {
          latest: exec,
          count: 1,
          errorCount: exec.status === 'error' ? 1 : 0,
        });
      }
    }
    return Array.from(map.values()).slice(0, 4);
  }, [toolExecutions]);

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-surface-border shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <Radio className="w-3.5 h-3.5 text-accent-speaking shrink-0" />
          <span className="text-[11px] font-mono font-bold tracking-wider text-hud-primary truncate">
            LIVE TRANSCRIPT
          </span>
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#0B1220] border border-surface-border text-hud-muted shrink-0 tabular-nums">
            {transcripts.length}
          </span>
          {toolExecutions.length > 0 && (
            <button
              type="button"
              onClick={onOpenActivity}
              className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-500/10 border border-neural-cyan/35 text-neural-cyan hover:bg-cyan-500/20 transition-colors shrink-0 tabular-nums"
              title="Open tool execution log"
            >
              {toolExecutions.length} {toolExecutions.length === 1 ? 'tool' : 'tools'}
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {transcripts.length > 0 && (
            <button
              type="button"
              onClick={onClearHistory}
              className="inline-flex items-center gap-1 text-[10px] font-mono text-hud-muted hover:text-white px-2 py-1 rounded bg-[#0B1220] hover:bg-white/10 border border-surface-border transition-colors shrink-0"
              title="Clear transcript history"
            >
              <Trash2 className="w-3 h-3 text-red-400" />
              <span>Clear</span>
            </button>
          )}
          {onCollapse && (
            <button
              type="button"
              onClick={onCollapse}
              aria-label="Collapse transcript dock"
              title="Collapse transcript dock"
              className="inline-flex items-center justify-center p-1 rounded bg-[#0B1220] hover:bg-white/10 border border-surface-border text-hud-muted hover:text-neural-cyan transition-colors shrink-0 focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
            >
              <PanelRightClose className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Compact Recent Tool Badge Strip */}
      {groupedTools.length > 0 && (
        <div className="px-3 py-1.5 border-b border-surface-border bg-[#060B14]/70 flex items-center gap-1.5 overflow-x-auto shrink-0">
          {groupedTools.map(({ latest, count, errorCount }) => {
            const isSuccess = latest.status === 'success';
            const earlierErrors = errorCount - (isSuccess ? 0 : 1);
            const titleText =
              count > 1
                ? `${latest.tool}() ×${count}${earlierErrors > 0 ? ` (${earlierErrors} failed earlier)` : ''} — latest: ${latest.detail}`
                : `${latest.tool}(): ${latest.detail}`;
            return (
              <button
                key={latest.tool}
                type="button"
                onClick={onOpenActivity}
                title={titleText}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border font-mono text-[9px] whitespace-nowrap shrink-0 transition-colors ${
                  isSuccess
                    ? 'bg-emerald-500/10 border-accent-speaking/35 text-emerald-300 hover:bg-emerald-500/20'
                    : 'bg-red-500/10 border-accent-listening/35 text-red-300 hover:bg-red-500/20'
                }`}
              >
                {isSuccess ? (
                  <CheckCircle2 className="w-2.5 h-2.5 shrink-0" />
                ) : (
                  <AlertTriangle className="w-2.5 h-2.5 shrink-0" />
                )}
                <span>{latest.tool}</span>
                {count > 1 && (
                  <span className="text-[9px] font-bold opacity-85 tabular-nums">×{count}</span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* Scrollable Message Stream */}
      <div className="flex-1 min-h-0 overflow-y-auto px-3.5 py-3 space-y-3 font-sans">
        {transcripts.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center p-4 gap-3 select-none">
            <div className="w-11 h-11 rounded-xl bg-[#0B1220] border border-surface-border flex items-center justify-center text-neural-cyan">
              <Terminal className="w-5 h-5 opacity-75" />
            </div>
            <div>
              <p className="text-[11px] font-mono font-semibold text-hud-primary tracking-wider">
                AWAITING INPUT
              </p>
              <p className="text-[11px] text-hud-muted mt-1">
                Press <span className="font-mono text-neural-cyan font-semibold">Ctrl+Space</span> or type below.
              </p>
            </div>
            <div className="flex flex-wrap justify-center gap-1.5 max-w-xs pt-1">
              {SUGGESTION_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onQuickPrompt?.(prompt)}
                  className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-[#0B1220] border border-surface-border text-hud-muted hover:text-hud-primary hover:border-neural-cyan/50 transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          transcripts.map((item) => {
            const isUser = item.role === 'user';
            return (
              <div
                key={item.id}
                className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
              >
                <div className="flex items-center gap-1.5 mb-1 text-[10px] font-mono text-hud-dim px-1">
                  <span
                    className={`font-bold tracking-wider ${
                      isUser ? 'text-neural-cyan' : 'text-accent-speaking'
                    }`}
                  >
                    {isUser ? 'USER' : 'KAIRO'}
                  </span>
                  <span>•</span>
                  <span className="tabular-nums">{item.timestamp}</span>
                </div>

                <div
                  className={`rounded-xl px-3.5 py-2 text-[13px] leading-relaxed max-w-[90%] break-words border ${
                    isUser
                      ? 'bg-[#0E223A] text-slate-100 border-neural-cyan/35'
                      : 'bg-[#0B1220] text-emerald-100 border-accent-speaking/30 font-mono text-[12px]'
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
