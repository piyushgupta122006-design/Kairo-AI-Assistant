import { useEffect, useState } from 'react';
import { SystemMetrics } from '../types/assistant';

const POLL_INTERVAL_MS = 5000;

export function useSystemMetrics(): { metrics: SystemMetrics | null } {
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);

  useEffect(() => {
    let isCancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;
    let controller: AbortController | null = null;

    const clearTimer = () => {
      if (timerId !== null) {
        clearTimeout(timerId);
        timerId = null;
      }
    };

    const abortInFlight = () => {
      if (controller) {
        controller.abort();
        controller = null;
      }
    };

    const scheduleNext = () => {
      clearTimer();
      if (isCancelled || document.visibilityState !== 'visible') return;
      timerId = setTimeout(() => {
        void poll();
      }, POLL_INTERVAL_MS);
    };

    const poll = async () => {
      if (isCancelled || document.visibilityState !== 'visible') return;
      abortInFlight();
      const nextController = new AbortController();
      controller = nextController;

      try {
        const res = await fetch('/api/metrics', { signal: nextController.signal });
        if (!res.ok) {
          if (!isCancelled) setMetrics(null);
        } else {
          const data: SystemMetrics = await res.json();
          if (!isCancelled) {
            setMetrics(data.status === 'success' ? data : null);
          }
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (!isCancelled) setMetrics(null);
      } finally {
        if (controller === nextController) {
          controller = null;
        }
        scheduleNext();
      }
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        void poll();
      } else {
        clearTimer();
        abortInFlight();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    if (document.visibilityState === 'visible') {
      void poll();
    }

    return () => {
      isCancelled = true;
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      clearTimer();
      abortInFlight();
    };
  }, []);

  return { metrics };
}
