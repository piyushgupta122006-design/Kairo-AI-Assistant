import React, { useState, useEffect, useRef } from 'react';
import {
  UploadCloud,
  FileText,
  FileCode,
  Trash2,
  AlertTriangle,
  RefreshCw,
  CheckCircle2,
} from 'lucide-react';

interface ContextData {
  active: boolean;
  filename: string | null;
  char_count: number;
  truncated: boolean;
}

interface FileDropzoneProps {
  onContextChange?: () => void;
}

export const FileDropzone: React.FC<FileDropzoneProps> = ({ onContextChange }) => {
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [activeContext, setActiveContext] = useState<ContextData>({
    active: false,
    filename: null,
    char_count: 0,
    truncated: false,
  });

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Fetch active document context from server on mount
  const fetchActiveContext = async () => {
    try {
      const res = await fetch('/api/context');
      if (res.ok) {
        const data: ContextData = await res.json();
        setActiveContext(data);
      }
    } catch (err) {
      console.warn('Failed to fetch active file context:', err);
    }
  };

  useEffect(() => {
    fetchActiveContext();
  }, []);

  const handleUploadFile = async (file: File) => {
    // Validate file extension
    const allowedExtensions = ['.pdf', '.docx', '.txt', '.py', '.js', '.ts', '.json', '.md', '.html', '.css'];
    const fileName = file.name.toLowerCase();
    const isAllowed = allowedExtensions.some((ext) => fileName.endsWith(ext));

    if (!isAllowed) {
      setStatusMessage({
        type: 'error',
        text: `Unsupported file format. Please upload PDF, DOCX, or code/text files.`,
      });
      return;
    }

    setIsUploading(true);
    setStatusMessage(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      // Mandatory Rule: Do NOT set Content-Type header so browser adds multipart boundary automatically
      const res = await fetch('/api/upload', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Upload failed with HTTP ${res.status}`);
      }

      const resData = await res.json();
      setActiveContext({
        active: true,
        filename: resData.filename,
        char_count: resData.char_count,
        truncated: resData.truncated,
      });

      setStatusMessage({
        type: 'success',
        text: `Loaded '${resData.filename}' (${resData.char_count.toLocaleString()} chars)`,
      });

      if (onContextChange) {
        onContextChange();
      }
    } catch (err: any) {
      setStatusMessage({
        type: 'error',
        text: err.message || 'File upload error',
      });
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const handleClearContext = async () => {
    try {
      const res = await fetch('/api/context', { method: 'DELETE' });
      if (res.ok) {
        setActiveContext({
          active: false,
          filename: null,
          char_count: 0,
          truncated: false,
        });
        setStatusMessage({
          type: 'success',
          text: 'Document context cleared from session.',
        });
        if (onContextChange) {
          onContextChange();
        }
      }
    } catch (err) {
      setStatusMessage({
        type: 'error',
        text: 'Failed to clear document context.',
      });
    }
  };

  // Drag and Drop Handlers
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

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleUploadFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      handleUploadFile(e.target.files[0]);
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
    <div className="flex flex-col h-full overflow-hidden hud-glass rounded-xl p-4 border border-surface-border">
      {/* Section Header */}
      <div className="flex items-center justify-between pb-3 mb-3 border-b border-surface-border shrink-0">
        <div className="flex items-center space-x-2">
          <FileText className="w-4 h-4 text-accent-idle" />
          <span className="text-xs font-mono font-bold tracking-wider text-hud-primary">
            DOCUMENT CONTEXT
          </span>
        </div>
        <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-surface-card border border-surface-border text-hud-muted">
          8K Max
        </span>
      </div>

      <div className="flex-1 min-h-0 flex flex-col space-y-3 overflow-y-auto pr-1">
        {/* Active Context Card */}
        {activeContext.active && activeContext.filename ? (
          <div className="p-3.5 rounded-xl bg-black/60 border border-emerald-500/30 flex flex-col space-y-2.5 transition-all">
            <div className="flex items-start justify-between">
              <div className="flex items-center space-x-2 overflow-hidden">
                <ContextFileIcon className="w-5 h-5 text-accent-speaking shrink-0" />
                <span className="text-xs font-mono font-semibold text-hud-primary truncate" title={activeContext.filename}>
                  {activeContext.filename}
                </span>
              </div>
              <button
                onClick={handleClearContext}
                className="p-1 rounded text-hud-muted hover:text-red-400 hover:bg-red-500/10 transition-colors"
                title="Clear loaded file context"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="flex items-center justify-between text-[11px] font-mono text-hud-muted pt-1 border-t border-surface-border">
              <span>Length:</span>
              <span className="text-hud-primary font-bold">
                {activeContext.char_count.toLocaleString()} chars
              </span>
            </div>

            {activeContext.truncated && (
              <div className="flex items-center space-x-1.5 px-2 py-1 rounded bg-amber-500/15 border border-amber-500/30 text-[10px] font-mono text-accent-thinking">
                <AlertTriangle className="w-3 h-3 shrink-0" />
                <span>Safeguard active: Truncated to 8,000 chars</span>
              </div>
            )}
          </div>
        ) : (
          <div className="p-3 rounded-lg bg-surface-card/40 border border-dashed border-surface-border text-center">
            <p className="text-[11px] font-mono text-hud-muted">No active document context in memory.</p>
          </div>
        )}

        {/* Drag and Drop Zone */}
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`flex-1 min-h-[140px] rounded-xl border-2 border-dashed p-4 flex flex-col items-center justify-center text-center cursor-pointer transition-all duration-200 select-none ${
            isDragging
              ? 'border-accent-idle bg-blue-500/10 shadow-glow-idle'
              : 'border-surface-border hover:border-accent-idle/60 bg-black/30 hover:bg-black/40'
          }`}
        >
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileSelect}
            className="hidden"
            accept=".pdf,.docx,.txt,.py,.js,.ts,.json,.md,.html,.css"
          />

          {isUploading ? (
            <div className="flex flex-col items-center space-y-2 text-accent-idle">
              <RefreshCw className="w-8 h-8 animate-spin" />
              <p className="text-xs font-mono">Parsing document...</p>
            </div>
          ) : (
            <>
              <div className="w-10 h-10 rounded-full bg-surface-card border border-surface-border flex items-center justify-center mb-2 text-accent-idle">
                <UploadCloud className="w-5 h-5" />
              </div>
              <p className="text-xs font-medium text-hud-primary">
                {isDragging ? 'Drop file to load' : 'Drag & drop file here'}
              </p>
              <p className="text-[11px] text-hud-muted mt-0.5">or click to browse</p>
            </>
          )}

          {/* Supported Format Pills */}
          <div className="flex flex-wrap justify-center gap-1 mt-3">
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-surface-card border border-surface-border text-hud-dim">
              .PDF
            </span>
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-surface-card border border-surface-border text-hud-dim">
              .DOCX
            </span>
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-surface-card border border-surface-border text-hud-dim">
              .PY / CODE
            </span>
            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-surface-card border border-surface-border text-hud-dim">
              .TXT / .MD
            </span>
          </div>
        </div>

        {/* Status / Error Toast Banner */}
        {statusMessage && (
          <div
            className={`p-2.5 rounded-lg border text-xs font-mono flex items-center space-x-2 shrink-0 ${
              statusMessage.type === 'success'
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                : 'bg-red-500/10 border-red-500/30 text-red-400'
            }`}
          >
            {statusMessage.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">{statusMessage.text}</span>
          </div>
        )}
      </div>
    </div>
  );
};
