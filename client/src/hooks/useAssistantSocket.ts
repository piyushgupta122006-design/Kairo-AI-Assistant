import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AssistantSocketHook,
  AssistantState,
  ClientWSMessage,
  ConnectionStatus,
  ReminderAlertItem,
  ServerWSMessage,
  ToolExecutionItem,
  TranscriptItem,
} from '../types/assistant';

const getWebSocketUrl = (): string => {
  if (typeof window !== 'undefined') {
    const isSecure = window.location.protocol === 'https:';
    const protocol = isSecure ? 'wss:' : 'ws:';
    // When served via Vite dev server (e.g. port 5173), route through Vite's WebSocket proxy
    if (window.location.port === '5173') {
      return `${protocol}//${window.location.host}/ws`;
    }
  }
  // Default to explicit IPv4 backend address to prevent Windows IPv6 connection refusals
  return 'ws://127.0.0.1:8000/ws';
};

const BARGE_IN_STORAGE_KEY = 'kairo_auto_barge_in';

const readStoredBargeInPref = (): { value: boolean; hasStored: boolean } => {
  try {
    const raw = window.localStorage.getItem(BARGE_IN_STORAGE_KEY);
    if (raw === 'true') return { value: true, hasStored: true };
    if (raw === 'false') return { value: false, hasStored: true };
  } catch {
    // Ignore storage access errors (e.g. restricted browsing modes)
  }
  return { value: true, hasStored: false };
};

const writeStoredBargeInPref = (enabled: boolean): void => {
  try {
    window.localStorage.setItem(BARGE_IN_STORAGE_KEY, String(enabled));
  } catch {
    // Ignore storage write errors
  }
};

export const useAssistantSocket = (): AssistantSocketHook => {
  const initialBargeInRef = useRef<{ value: boolean; hasStored: boolean } | null>(null);
  if (initialBargeInRef.current === null) {
    initialBargeInRef.current =
      typeof window !== 'undefined' ? readStoredBargeInPref() : { value: true, hasStored: false };
  }

  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('CONNECTING');
  const [assistantState, setAssistantState] = useState<AssistantState>('IDLE');
  const [autoBargeIn, setAutoBargeInState] = useState<boolean>(initialBargeInRef.current.value);
  const [transcripts, setTranscripts] = useState<TranscriptItem[]>([]);
  const [toolExecutions, setToolExecutions] = useState<ToolExecutionItem[]>([]);
  const [reminderAlerts, setReminderAlerts] = useState<ReminderAlertItem[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const retryCountRef = useRef<number>(0);
  const isMountedRef = useRef<boolean>(true);
  const autoBargeInRef = useRef<boolean>(initialBargeInRef.current.value);
  const hasStoredBargeInPrefRef = useRef<boolean>(initialBargeInRef.current.hasStored);
  const pendingBargeInSyncRef = useRef<boolean | null>(null);

  const sendMessage = useCallback((msg: ClientWSMessage) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    } else {
      console.warn('Cannot send message: WebSocket is not open', msg);
    }
  }, []);

  const startListening = useCallback(() => {
    sendMessage({ type: 'START_LISTENING' });
  }, [sendMessage]);

  const stopListening = useCallback(() => {
    sendMessage({ type: 'STOP_LISTENING' });
  }, [sendMessage]);

  const sendTextCommand = useCallback((text: string) => {
    const cleanText = text.trim();
    if (!cleanText) return;
    sendMessage({
      type: 'TEXT_COMMAND',
      payload: { text: cleanText },
    });
  }, [sendMessage]);

  const stopSpeaking = useCallback(() => {
    sendMessage({ type: 'STOP_SPEAKING' });
  }, [sendMessage]);

  const sendDirectTool = useCallback((tool: string, args?: Record<string, unknown>) => {
    sendMessage({ type: 'DIRECT_TOOL', payload: { tool, args } });
  }, [sendMessage]);

  const setAutoBargeIn = useCallback((enabled: boolean) => {
    pendingBargeInSyncRef.current = null;
    hasStoredBargeInPrefRef.current = true;
    autoBargeInRef.current = enabled;
    setAutoBargeInState(enabled);
    writeStoredBargeInPref(enabled);
    sendMessage({ type: 'SET_BARGE_IN', payload: { enabled } });
  }, [sendMessage]);

  const dismissAlert = useCallback((id: number) => {
    setReminderAlerts((prev) => prev.filter((alert) => alert.id !== id));
  }, []);

  const clearTranscripts = useCallback(() => {
    setTranscripts([]);
  }, []);

  const connect = useCallback(() => {
    if (!isMountedRef.current) return;

    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.onerror = null;
      wsRef.current.close();
    }

    const url = getWebSocketUrl();
    setConnectionStatus('CONNECTING');

    try {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!isMountedRef.current) return;
        setConnectionStatus('CONNECTED');
        retryCountRef.current = 0; // Reset exponential backoff counter on success
        console.log(`[Kairo WS] Connected to ${url}`);
        if (hasStoredBargeInPrefRef.current) {
          const desired = autoBargeInRef.current;
          pendingBargeInSyncRef.current = desired;
          ws.send(JSON.stringify({ type: 'SET_BARGE_IN', payload: { enabled: desired } }));
        }
      };

      ws.onmessage = (event) => {
        if (!isMountedRef.current) return;
        try {
          const data: ServerWSMessage = JSON.parse(event.data);

          switch (data.type) {
            case 'STATE_CHANGE':
              setAssistantState(data.payload.state);
              break;

            case 'TRANSCRIPT':
              setTranscripts((prev) => [
                ...prev,
                {
                  id: `${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
                  role: data.payload.role,
                  text: data.payload.text,
                  timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
                },
              ]);
              break;

            case 'TOOL_EXECUTION':
              setToolExecutions((prev) => [
                ...prev,
                {
                  id: `${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
                  tool: data.payload.tool,
                  status: data.payload.status,
                  detail: data.payload.detail,
                  timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
                },
              ]);
              break;

            case 'REMINDER_ALERT':
              setReminderAlerts((prev) => [
                ...prev,
                {
                  id: data.payload.id,
                  title: data.payload.title,
                  time: data.payload.time,
                  timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                },
              ]);
              break;

            case 'BARGE_IN_STATUS': {
              const serverEnabled = data.payload.enabled;
              if (
                pendingBargeInSyncRef.current !== null &&
                serverEnabled !== pendingBargeInSyncRef.current
              ) {
                break;
              }
              pendingBargeInSyncRef.current = null;
              autoBargeInRef.current = serverEnabled;
              setAutoBargeInState(serverEnabled);
              writeStoredBargeInPref(serverEnabled);
              break;
            }

            default:
              console.log('[Kairo WS] Unhandled server message:', data);
          }
        } catch (err) {
          console.error('[Kairo WS] Failed to parse incoming WebSocket message:', err);
        }
      };

      ws.onerror = (err) => {
        console.warn('[Kairo WS] WebSocket error occurred:', err);
        if (isMountedRef.current) {
          setConnectionStatus('ERROR');
        }
      };

      ws.onclose = () => {
        if (!isMountedRef.current) return;
        setConnectionStatus('DISCONNECTED');
        wsRef.current = null;

        // Exponential backoff reconnection calculation
        const baseDelay = 1000;
        const maxDelay = 15000;
        const delay = Math.min(baseDelay * Math.pow(1.5, retryCountRef.current), maxDelay);

        console.log(`[Kairo WS] Disconnected. Reconnecting in ${Math.round(delay)}ms (attempt ${retryCountRef.current + 1})...`);

        if (reconnectTimeoutRef.current) {
          clearTimeout(reconnectTimeoutRef.current);
        }

        reconnectTimeoutRef.current = setTimeout(() => {
          retryCountRef.current += 1;
          connect();
        }, delay);
      };
    } catch (err) {
      console.error('[Kairo WS] Failed to initialize WebSocket connection:', err);
      setConnectionStatus('ERROR');
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    connect();

    return () => {
      isMountedRef.current = false;
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.onerror = null;
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  return {
    connectionStatus,
    assistantState,
    autoBargeIn,
    transcripts,
    toolExecutions,
    reminderAlerts,
    startListening,
    stopListening,
    sendTextCommand,
    stopSpeaking,
    sendDirectTool,
    setAutoBargeIn,
    dismissAlert,
    clearTranscripts,
  };
};
