import { useCallback, useEffect, useState } from 'react';
import { DocumentContext } from '../types/assistant';

export const ALLOWED_DOC_EXTENSIONS = [
  '.pdf',
  '.docx',
  '.txt',
  '.py',
  '.js',
  '.ts',
  '.json',
  '.md',
  '.html',
  '.css',
] as const;

export const ALLOWED_DOC_ACCEPT = ALLOWED_DOC_EXTENSIONS.join(',');

const EMPTY_CONTEXT: DocumentContext = {
  active: false,
  filename: null,
  char_count: 0,
  truncated: false,
};

export interface DocumentStatusMessage {
  type: 'success' | 'error';
  text: string;
}

export function useDocumentContext() {
  const [activeContext, setActiveContext] = useState<DocumentContext>(EMPTY_CONTEXT);
  const [isUploading, setIsUploading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<DocumentStatusMessage | null>(null);

  const refreshContext = useCallback(async () => {
    try {
      const res = await fetch('/api/context');
      if (res.ok) {
        const data: DocumentContext = await res.json();
        setActiveContext(data);
      }
    } catch {
      // Silently ignore initial poll error if backend is still starting up
    }
  }, []);

  useEffect(() => {
    void refreshContext();
  }, [refreshContext]);

  const uploadFile = useCallback(async (file: File): Promise<boolean> => {
    const fileName = file.name.toLowerCase();
    const isAllowed = ALLOWED_DOC_EXTENSIONS.some((ext) => fileName.endsWith(ext));

    if (!isAllowed) {
      setStatusMessage({
        type: 'error',
        text: 'Unsupported format. Upload PDF, DOCX, or code/text files.',
      });
      return false;
    }

    setIsUploading(true);
    setStatusMessage(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      // Do NOT set Content-Type manually so the browser sets the multipart boundary.
      const res = await fetch('/api/upload', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Upload failed (HTTP ${res.status})`);
      }

      const resData = await res.json();
      setActiveContext({
        active: true,
        filename: resData.filename,
        char_count: resData.char_count,
        truncated: Boolean(resData.truncated),
      });
      setStatusMessage({
        type: 'success',
        text: `Loaded '${resData.filename}' (${Number(resData.char_count).toLocaleString()} chars)`,
      });
      return true;
    } catch (err) {
      const message = err instanceof Error ? err.message : 'File upload error';
      setStatusMessage({ type: 'error', text: message });
      return false;
    } finally {
      setIsUploading(false);
    }
  }, []);

  const clearContext = useCallback(async () => {
    try {
      const res = await fetch('/api/context', { method: 'DELETE' });
      if (res.ok) {
        setActiveContext(EMPTY_CONTEXT);
        setStatusMessage({
          type: 'success',
          text: 'Document context cleared.',
        });
      } else {
        setStatusMessage({
          type: 'error',
          text: 'Failed to clear document context.',
        });
      }
    } catch {
      setStatusMessage({
        type: 'error',
        text: 'Failed to clear document context.',
      });
    }
  }, []);

  const dismissStatus = useCallback(() => {
    setStatusMessage(null);
  }, []);

  return {
    activeContext,
    isUploading,
    statusMessage,
    uploadFile,
    clearContext,
    dismissStatus,
  };
}
