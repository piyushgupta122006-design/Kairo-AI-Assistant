import React, { useRef, useState } from 'react';
import { DocumentContext } from '../types/assistant';
import {
  ALLOWED_DOC_ACCEPT,
  DocumentStatusMessage,
} from '../hooks/useDocumentContext';
import {
  AlertTriangle,
  CheckCircle2,
  FileCode,
  FileText,
  RefreshCw,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';

interface FileDropzoneProps {
  activeContext: DocumentContext;
  isUploading: boolean;
  statusMessage: DocumentStatusMessage | null;
  onUploadFile: (file: File) => Promise<boolean>;
  onClearContext: () => Promise<void>;
  onDismissStatus: () => void;
}

export const FileDropzone: React.FC<FileDropzoneProps> = ({
  activeContext,
  isUploading,
  statusMessage,
  onUploadFile,
  onClearContext,
  onDismissStatus,
}) => {
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      void onUploadFile(file);
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    // Always reset so re-uploading the same filename after clearing triggers onChange.
    e.target.value = '';
    if (file) {
      void onUploadFile(file);
    }
  };

  const getFileIcon = (filename: string | null) => {
    if (!filename) return FileText;
    const lower = filename.toLowerCase();
    if (lower.endsWith('.py') || lower.endsWith('.js') || lower.endsWith('.ts') || lower.endsWith('.json')) {
      return FileCode;
    }
    return FileText;
  };

  const ContextFileIcon = getFileIcon(activeContext.filename);

  return (
    <div className="flex-1 min-h-0 overflow-y-auto p-4 xl:p-6">
      <div className="neural-panel rounded-xl p-4 xl:p-5 flex flex-col gap-4 h-full min-h-[340px]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-surface-border pb-2.5 shrink-0">
          <div className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-neural-cyan" />
            <h2 className="font-mono text-xs font-bold tracking-wider text-hud-primary">
              DOCUMENT CONTEXT
            </h2>
          </div>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#060B14] border border-surface-border text-hud-muted">
            8K Char Cap
          </span>
        </div>

        {/* Active Context Card */}
        {activeContext.active && activeContext.filename ? (
          <div className="p-3.5 rounded-xl bg-[#060B14] border border-neural-cyan/40 flex flex-col gap-2.5 shrink-0">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <ContextFileIcon className="w-5 h-5 text-neural-cyan shrink-0" />
                <span
                  className="text-xs font-mono font-semibold text-hud-primary truncate"
                  title={activeContext.filename}
                >
                  {activeContext.filename}
                </span>
              </div>
              <button
                type="button"
                onClick={() => void onClearContext()}
                className="inline-flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-hud-muted hover:text-red-300 hover:bg-red-500/10 border border-transparent hover:border-red-500/30 transition-colors shrink-0"
                title="Clear loaded file context"
              >
                <Trash2 className="w-3 h-3" />
                <span>Clear</span>
              </button>
            </div>

            <div className="flex items-center justify-between text-[11px] font-mono text-hud-muted pt-2 border-t border-surface-border">
              <span>Extracted Length</span>
              <span className="text-hud-primary font-bold tabular-nums">
                {activeContext.char_count.toLocaleString()} chars
              </span>
            </div>

            {activeContext.truncated && (
              <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-amber-500/10 border border-accent-thinking/35 text-[10px] font-mono text-accent-thinking">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                <span>Safeguard active: Truncated to 8,000 chars</span>
              </div>
            )}
          </div>
        ) : (
          <div className="p-3 rounded-lg bg-[#060B14]/70 border border-dashed border-surface-border text-center shrink-0">
            <p className="text-[11px] font-mono text-hud-muted">
              No active document loaded in session memory.
            </p>
          </div>
        )}

        {/* Drag & Drop Zone */}
        <div
          role="button"
          tabIndex={0}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`flex-1 min-h-[160px] rounded-xl border-2 border-dashed p-5 flex flex-col items-center justify-center text-center cursor-pointer transition-colors select-none focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${
            isDragging
              ? 'border-neural-cyan bg-cyan-500/10'
              : 'border-surface-border hover:border-neural-cyan/60 bg-[#060B14]/75 hover:bg-[#0B1220]'
          }`}
        >
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileSelect}
            className="hidden"
            accept={ALLOWED_DOC_ACCEPT}
          />

          {isUploading ? (
            <div className="flex flex-col items-center gap-2 text-neural-cyan">
              <RefreshCw className="w-8 h-8 animate-spin" />
              <p className="text-xs font-mono">Parsing document...</p>
            </div>
          ) : (
            <>
              <div className="w-11 h-11 rounded-full bg-[#0E1728] border border-surface-border flex items-center justify-center mb-2.5 text-neural-cyan">
                <UploadCloud className="w-5 h-5" />
              </div>
              <p className="text-xs font-semibold text-hud-primary">
                {isDragging ? 'Drop file to load context' : 'Drag & drop file here'}
              </p>
              <p className="text-[11px] text-hud-muted mt-1">or click to browse local files</p>
            </>
          )}

          <div className="flex flex-wrap justify-center gap-1.5 mt-4">
            {['.PDF', '.DOCX', '.PY / CODE', '.TXT / .MD'].map((fmt) => (
              <span
                key={fmt}
                className="text-[9px] font-mono px-2 py-0.5 rounded bg-[#0E1728] border border-surface-border text-hud-dim"
              >
                {fmt}
              </span>
            ))}
          </div>
        </div>

        {/* Status / Error Banner */}
        {statusMessage && (
          <div
            className={`px-3 py-2 rounded-lg border text-xs font-mono flex items-center justify-between gap-2 shrink-0 ${
              statusMessage.type === 'success'
                ? 'bg-emerald-500/10 border-accent-speaking/40 text-emerald-300'
                : 'bg-red-500/10 border-accent-listening/40 text-red-300'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              {statusMessage.type === 'success' ? (
                <CheckCircle2 className="w-4 h-4 shrink-0" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0" />
              )}
              <span className="truncate" title={statusMessage.text}>
                {statusMessage.text}
              </span>
            </div>
            <button
              type="button"
              onClick={onDismissStatus}
              aria-label="Dismiss upload message"
              className="p-0.5 text-current opacity-70 hover:opacity-100 shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
