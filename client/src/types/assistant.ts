export type AssistantState = 'IDLE' | 'LISTENING' | 'THINKING' | 'SPEAKING';

export type ConnectionStatus = 'CONNECTING' | 'CONNECTED' | 'DISCONNECTED' | 'ERROR';

export interface TranscriptItem {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  timestamp: string;
}

export interface ToolExecutionItem {
  id: string;
  tool: string;
  status: 'success' | 'error';
  detail: string;
  timestamp: string;
}

export interface ReminderAlertItem {
  id: number;
  title: string;
  time: string;
  timestamp: string;
}

// Client to Server Messages
export type ClientWSMessage =
  | { type: 'START_LISTENING' }
  | { type: 'STOP_LISTENING' }
  | { type: 'TEXT_COMMAND'; payload: { text: string } }
  | { type: 'STOP_SPEAKING' }
  | { type: 'DIRECT_TOOL'; payload: { tool: string; args?: Record<string, unknown> } }
  | { type: 'SET_BARGE_IN'; payload: { enabled: boolean } };

// Server to Client Messages
export type ServerWSMessage =
  | { type: 'STATE_CHANGE'; payload: { state: AssistantState } }
  | { type: 'TRANSCRIPT'; payload: { role: 'user' | 'assistant'; text: string } }
  | { type: 'TOOL_EXECUTION'; payload: { tool: string; status: 'success' | 'error'; detail: string } }
  | { type: 'REMINDER_ALERT'; payload: { id: number; title: string; time: string } }
  | { type: 'BARGE_IN_STATUS'; payload: { enabled: boolean } };

export interface AssistantSocketHook {
  connectionStatus: ConnectionStatus;
  assistantState: AssistantState;
  autoBargeIn: boolean;
  transcripts: TranscriptItem[];
  toolExecutions: ToolExecutionItem[];
  reminderAlerts: ReminderAlertItem[];
  startListening: () => void;
  stopListening: () => void;
  sendTextCommand: (text: string) => void;
  stopSpeaking: () => void;
  sendDirectTool: (tool: string, args?: Record<string, unknown>) => void;
  setAutoBargeIn: (enabled: boolean) => void;
  dismissAlert: (id: number) => void;
  clearTranscripts: () => void;
}

export type NavView = 'hub' | 'tools' | 'docs' | 'activity';

export type ModuleId = 'voice' | 'vision' | 'search' | 'os' | 'docs' | 'health';

export interface SystemMetrics {
  cpu_percent: number | null;
  ram_percent: number | null;
  ram_available_gb: number | null;
  battery_percent: number | null;
  battery_plugged: boolean | null;
  has_battery: boolean;
  status: 'success' | 'error';
}

export interface DocumentContext {
  active: boolean;
  filename: string | null;
  char_count: number;
  truncated: boolean;
}

export interface ReminderHistoryItem extends ReminderAlertItem {
  dismissed: boolean;
}
