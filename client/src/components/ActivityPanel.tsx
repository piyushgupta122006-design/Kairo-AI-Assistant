import React from 'react';
import { ReminderHistoryItem, ToolExecutionItem } from '../types/assistant';
import {
  Activity,
  AlertTriangle,
  Bell,
  CheckCircle2,
  Terminal,
  X,
} from 'lucide-react';

interface ActivityPanelProps {
  toolExecutions: ToolExecutionItem[];
  alertHistory: ReminderHistoryItem[];
  onDismissAlert: (id: number) => void;
}

export const ActivityPanel: React.FC<ActivityPanelProps> = ({
  toolExecutions,
  alertHistory,
  onDismissAlert,
}) => {
  const newestToolsFirst = [...toolExecutions].reverse();
  const newestAlertsFirst = [...alertHistory].reverse();
  const activeCount = alertHistory.filter((a) => !a.dismissed).length;

  return (
    <div className="flex-1 min-h-0 flex flex-col gap-4 p-4 xl:p-6 overflow-hidden">
      {/* Due Reminder Alerts History */}
      <section className="neural-panel rounded-xl p-4 shrink-0 flex flex-col max-h-[38%] overflow-hidden">
        <div className="flex items-center justify-between border-b border-surface-border pb-2.5 mb-2.5 shrink-0">
          <div className="flex items-center gap-2">
            <Bell className="w-4 h-4 text-accent-thinking" />
            <h2 className="font-mono text-xs font-bold tracking-wider text-hud-primary">
              REMINDER ALERTS HISTORY
            </h2>
          </div>
          <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-[#060B14] border border-surface-border text-hud-muted">
            {activeCount} active / {alertHistory.length} total
          </span>
        </div>

        <div className="overflow-y-auto space-y-2 pr-1">
          {newestAlertsFirst.length === 0 ? (
            <p className="text-xs font-mono text-hud-dim py-3 text-center">
              No due reminder alerts in this session.
            </p>
          ) : (
            newestAlertsFirst.map((alert) => (
              <div
                key={`${alert.id}-${alert.timestamp}`}
                className={`flex items-center justify-between gap-3 rounded-lg p-2.5 border text-xs ${
                  alert.dismissed
                    ? 'bg-[#060B14]/70 border-surface-border opacity-65'
                    : 'bg-amber-950/25 border-accent-thinking/45'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-hud-primary truncate">{alert.title}</span>
                    {alert.dismissed && (
                      <span className="text-[9px] font-mono px-1.5 py-0.5 rounded border border-surface-border text-hud-dim shrink-0">
                        DISMISSED
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-[10px] text-hud-muted mt-0.5">
                    Due: {alert.time} • Fired: {alert.timestamp}
                  </div>
                </div>
                {!alert.dismissed && (
                  <button
                    type="button"
                    onClick={() => onDismissAlert(alert.id)}
                    aria-label={`Dismiss reminder ${alert.title}`}
                    className="p-1 rounded text-hud-muted hover:text-white hover:bg-white/10 shrink-0"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      {/* Tool Execution Log */}
      <section className="flex-1 min-h-0 neural-panel rounded-xl p-4 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between border-b border-surface-border pb-2.5 mb-2.5 shrink-0">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-neural-cyan" />
            <h2 className="font-mono text-xs font-bold tracking-wider text-hud-primary">
              TOOL EXECUTION LOG
            </h2>
          </div>
          <span className="font-mono text-[10px] text-hud-muted">
            {toolExecutions.length} calls
          </span>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-1 font-mono text-xs">
          {newestToolsFirst.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-hud-dim text-[11px] gap-2">
              <Activity className="w-5 h-5 text-neural-cyan opacity-40" />
              <span>Awaiting tool dispatches...</span>
            </div>
          ) : (
            newestToolsFirst.map((exec) => {
              const isSuccess = exec.status === 'success';
              return (
                <div
                  key={exec.id}
                  className="p-3 rounded-lg bg-[#060B14] border border-surface-border space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-neural-cyan text-[11px] truncate">
                      {exec.tool}()
                    </span>
                    <div className="flex items-center gap-2 shrink-0">
                      <span
                        className={`text-[9px] px-1.5 py-0.5 rounded border inline-flex items-center gap-1 ${
                          isSuccess
                            ? 'text-accent-speaking bg-emerald-500/10 border-accent-speaking/35'
                            : 'text-accent-listening bg-red-500/10 border-accent-listening/35'
                        }`}
                      >
                        {isSuccess ? (
                          <CheckCircle2 className="w-2.5 h-2.5" />
                        ) : (
                          <AlertTriangle className="w-2.5 h-2.5" />
                        )}
                        {exec.status.toUpperCase()}
                      </span>
                      <span className="text-[10px] text-hud-dim tabular-nums">
                        {exec.timestamp}
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-hud-muted break-words leading-relaxed">
                    {exec.detail}
                  </p>
                </div>
              );
            })
          )}
        </div>
      </section>
    </div>
  );
};
