import React, { useRef } from 'react';
import {
  AssistantState,
  DocumentContext,
  ReminderAlertItem,
  ToolExecutionItem,
  TranscriptItem,
} from '../types/assistant';
import {
  ALLOWED_DOC_ACCEPT,
  DocumentStatusMessage,
} from '../hooks/useDocumentContext';
import { ChatFeed } from './ChatFeed';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  FileText,
  Mic,
  MicOff,
  PanelRightOpen,
  Paperclip,
  RefreshCw,
  Send,
  Square,
  X,
} from 'lucide-react';

interface TranscriptDockProps {
  isOpen: boolean;
  onToggleOpen: () => void;
  assistantState: AssistantState;
  transcripts: TranscriptItem[];
  toolExecutions: ToolExecutionItem[];
  reminderAlerts: ReminderAlertItem[];
  activeContext: DocumentContext;
  isUploading: boolean;
  uploadStatus: DocumentStatusMessage | null;
  inputCommand: string;
  inputRef: React.RefObject<HTMLInputElement>;
  onInputChange: (val: string) => void;
  onSubmitCommand: (e: React.FormEvent) => void;
  onVoiceAction: () => void;
  onStopSpeaking: () => void;
  onDismissAlert: (id: number) => void;
  onClearTranscripts: () => void;
  onUploadFile: (file: File) => Promise<boolean>;
  onClearDocContext: () => Promise<void>;
  onDismissUploadStatus: () => void;
  onOpenDocs: () => void;
  onOpenActivity: () => void;
  onQuickPrompt: (text: string) => void;
}

export const TranscriptDock: React.FC<TranscriptDockProps> = ({
  isOpen,
  onToggleOpen,
  assistantState,
  transcripts,
  toolExecutions,
  reminderAlerts,
  activeContext,
  isUploading,
  uploadStatus,
  inputCommand,
  inputRef,
  onInputChange,
  onSubmitCommand,
  onVoiceAction,
  onStopSpeaking,
  onDismissAlert,
  onClearTranscripts,
  onUploadFile,
  onClearDocContext,
  onDismissUploadStatus,
  onOpenDocs,
  onOpenActivity,
  onQuickPrompt,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const isListening = assistantState === 'LISTENING';
  const isSpeaking = assistantState === 'SPEAKING';
  const isThinking = assistantState === 'THINKING';

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    // Always reset so re-uploading the same filename after clearing triggers onChange.
    e.target.value = '';
    if (file) {
      void onUploadFile(file);
    }
  };

  if (!isOpen) {
    return (
      <aside
        aria-label="Transcript dock collapsed"
        className="w-10 shrink-0 min-h-0 flex flex-col items-center py-2.5 gap-3 border-l border-surface-border bg-[#070D19] overflow-hidden"
      >
        <button
          type="button"
          onClick={onToggleOpen}
          aria-label="Expand transcript dock"
          title="Expand transcript dock"
          className="w-7 h-7 rounded-md border border-surface-border bg-[#0B1220] text-hud-muted hover:text-neural-cyan hover:border-neural-cyan/50 flex items-center justify-center shrink-0 transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
        >
          <PanelRightOpen className="w-3.5 h-3.5" />
        </button>

        {reminderAlerts.length > 0 && (
          <button
            type="button"
            onClick={onToggleOpen}
            aria-label={`${reminderAlerts.length} due reminders`}
            title={`${reminderAlerts.length} due reminder(s)`}
            className="min-w-[20px] h-5 px-1 rounded-full bg-accent-thinking text-[#060B14] font-mono text-[9px] font-bold flex items-center justify-center shrink-0"
          >
            {reminderAlerts.length > 9 ? '9+' : reminderAlerts.length}
          </button>
        )}

        {activeContext.active && (
          <span
            aria-hidden="true"
            title={activeContext.filename ? `Loaded: ${activeContext.filename}` : 'Document loaded'}
            className="w-2 h-2 rounded-full bg-neural-cyan shrink-0"
          />
        )}

        <button
          type="button"
          onClick={onToggleOpen}
          className="flex-1 min-h-0 flex items-center justify-center text-hud-dim hover:text-hud-primary transition-colors focus:outline-none"
          title="Expand transcript dock"
        >
          <span className="font-mono text-[10px] font-semibold tracking-[0.2em] [writing-mode:vertical-rl] rotate-180 select-none">
            TRANSCRIPT
          </span>
        </button>
      </aside>
    );
  }

  return (
    <>
      {/* Narrow-viewport scrim (solid translucent fill, zero backdrop-blur) */}
      <div
        onClick={onToggleOpen}
        aria-hidden="true"
        className="lg:hidden absolute inset-0 bg-[#04080F]/75 z-20"
      />
      <aside className="absolute right-0 top-0 bottom-0 z-30 w-full max-w-[400px] sm:w-[380px] shadow-2xl lg:static lg:z-auto lg:w-[35%] lg:min-w-[320px] lg:max-w-[660px] lg:shadow-none shrink-0 min-h-0 flex flex-col border-l border-surface-border bg-[#070D19] overflow-hidden">
      {/* Active Due Reminder Banner(s) */}
      {reminderAlerts.length > 0 && (
        <div className="shrink-0 max-h-28 overflow-y-auto px-3 pt-2.5 pb-1 space-y-1.5 border-b border-accent-thinking/35 bg-amber-950/20">
          {reminderAlerts.map((alert) => (
            <div
              key={alert.id}
              className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 bg-[#0B1220] border border-accent-thinking/45 text-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Bell className="w-3.5 h-3.5 text-accent-thinking shrink-0" />
                <span className="text-hud-primary font-medium truncate">{alert.title}</span>
                <span className="text-[10px] font-mono text-hud-muted shrink-0 tabular-nums">
                  {alert.timestamp}
                </span>
              </div>
              <button
                type="button"
                onClick={() => onDismissAlert(alert.id)}
                aria-label={`Dismiss reminder ${alert.title}`}
                className="p-0.5 text-hud-muted hover:text-white shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Active Document Mini-Pill */}
      {activeContext.active && activeContext.filename && (
        <div className="shrink-0 px-3 py-2 border-b border-surface-border bg-[#060B14] flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={onOpenDocs}
            className="flex items-center gap-2 min-w-0 text-left group"
            title={`Open ${activeContext.filename} in Docs`}
          >
            <FileText className="w-3.5 h-3.5 text-neural-cyan shrink-0" />
            <span className="text-[11px] font-mono text-hud-primary truncate group-hover:text-neural-cyan transition-colors">
              {activeContext.filename}
            </span>
            <span className="text-[9px] font-mono text-hud-dim shrink-0 tabular-nums">
              {activeContext.char_count.toLocaleString()}c
            </span>
            {activeContext.truncated && (
              <span className="text-[9px] font-mono px-1 rounded bg-amber-500/15 text-accent-thinking shrink-0">
                8K
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => void onClearDocContext()}
            aria-label="Clear active document context"
            title="Clear document context"
            className="p-0.5 rounded text-hud-muted hover:text-red-300 hover:bg-red-500/10 shrink-0"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Scrollable Live ChatFeed */}
      <div className="flex-1 min-h-0 overflow-hidden">
        <ChatFeed
          transcripts={transcripts}
          toolExecutions={toolExecutions}
          onClearHistory={onClearTranscripts}
          onQuickPrompt={onQuickPrompt}
          onOpenActivity={onOpenActivity}
          onCollapse={onToggleOpen}
        />
      </div>

      {/* Inline Upload Feedback Banner */}
      {uploadStatus && (
        <div
          className={`shrink-0 mx-3 mb-1.5 px-2.5 py-1.5 rounded-lg border text-[10px] font-mono flex items-center justify-between gap-2 ${
            uploadStatus.type === 'success'
              ? 'bg-emerald-500/10 border-accent-speaking/40 text-emerald-300'
              : 'bg-red-500/10 border-accent-listening/40 text-red-300'
          }`}
        >
          <div className="flex items-center gap-1.5 min-w-0">
            {uploadStatus.type === 'success' ? (
              <CheckCircle2 className="w-3 h-3 shrink-0" />
            ) : (
              <AlertTriangle className="w-3 h-3 shrink-0" />
            )}
            <span className="truncate" title={uploadStatus.text}>
              {uploadStatus.text}
            </span>
          </div>
          <button
            type="button"
            onClick={onDismissUploadStatus}
            aria-label="Dismiss status"
            className="opacity-70 hover:opacity-100 shrink-0"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      )}

      {/* Bottom Command Dock */}
      <div className="shrink-0 p-3 border-t border-surface-border bg-[#060B14]">
        <input
          type="file"
          ref={fileInputRef}
          onChange={handleFileSelect}
          className="hidden"
          accept={ALLOWED_DOC_ACCEPT}
        />

        <form onSubmit={onSubmitCommand} className="flex items-center gap-1.5">
          {/* Paperclip Quick Upload */}
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isUploading}
            aria-label="Upload document"
            title="Upload document (PDF, DOCX, code, text)"
            className="h-9 w-9 rounded-lg border border-surface-border bg-[#0B1220] hover:border-neural-cyan/50 text-hud-muted hover:text-neural-cyan flex items-center justify-center shrink-0 transition-colors disabled:opacity-50 focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
          >
            {isUploading ? (
              <RefreshCw className="w-4 h-4 animate-spin text-neural-cyan" />
            ) : (
              <Paperclip className="w-4 h-4" />
            )}
          </button>

          {/* Command Text Input */}
          <input
            ref={inputRef}
            type="text"
            value={inputCommand}
            onChange={(e) => onInputChange(e.target.value)}
            placeholder="Message Kairo or invoke a tool..."
            aria-label="Command input"
            className="flex-1 min-w-0 h-9 rounded-lg bg-[#0B1220] border border-surface-border px-3 text-xs text-hud-primary placeholder-hud-dim focus:outline-none focus:border-neural-cyan focus:ring-1 focus:ring-neural-cyan/50"
          />

          {/* Stop Speaking Interrupt (only when SPEAKING) */}
          {isSpeaking && (
            <button
              type="button"
              onClick={onStopSpeaking}
              aria-label="Stop speaking"
              title="Stop speaking (Ctrl+Space)"
              className="h-9 px-2.5 rounded-lg border border-accent-listening/60 bg-red-500/15 hover:bg-red-500/25 text-red-300 flex items-center justify-center shrink-0 transition-colors"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
            </button>
          )}

          {/* Mic Toggle */}
          <button
            type="button"
            onClick={onVoiceAction}
            disabled={isThinking}
            aria-label={isListening ? 'Stop listening' : isSpeaking ? 'Interrupt speech' : 'Start listening'}
            title="Toggle mic (Ctrl+Space)"
            className={`h-9 w-9 rounded-lg border flex items-center justify-center shrink-0 transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${
              isListening
                ? 'bg-accent-listening border-accent-listening text-white animate-pulse'
                : isThinking
                ? 'bg-[#0B1220] border-surface-border text-hud-dim opacity-50 cursor-wait'
                : 'bg-[#0B1220] border-surface-border text-hud-muted hover:text-accent-listening hover:border-accent-listening/50'
            }`}
          >
            {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>

          {/* Send Button */}
          <button
            type="submit"
            disabled={!inputCommand.trim()}
            aria-label="Send message"
            title="Send command"
            className="h-9 w-9 rounded-lg border border-neural-cyan/50 bg-cyan-500/15 hover:bg-neural-cyan hover:text-[#060B14] text-neural-cyan flex items-center justify-center shrink-0 transition-colors disabled:opacity-35 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan"
          >
            <Send className="w-3.5 h-3.5" />
          </button>
        </form>

        <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-hud-dim px-0.5">
          <span>
            <kbd className="px-1 py-0.5 rounded bg-[#0B1220] border border-surface-border text-hud-muted">
              Ctrl+Space
            </kbd>{' '}
            voice toggle
          </span>
          <span>{isThinking ? 'Processing...' : isSpeaking ? 'Speaking — click stop to interrupt' : 'Ready'}</span>
        </div>
      </div>
    </aside>
    </>
  );
};
