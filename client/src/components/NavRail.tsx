import React from 'react';
import { NavView } from '../types/assistant';
import { Activity, FileText, Network, Wrench } from 'lucide-react';

interface NavRailProps {
  activeView: NavView;
  onSelectView: (view: NavView) => void;
  hasActiveDoc: boolean;
  activeAlertCount: number;
}

const NAV_ITEMS: Array<{ id: NavView; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'hub', label: 'Hub', icon: Network },
  { id: 'tools', label: 'Tools', icon: Wrench },
  { id: 'docs', label: 'Docs', icon: FileText },
  { id: 'activity', label: 'Activity', icon: Activity },
];

export const NavRail: React.FC<NavRailProps> = ({
  activeView,
  onSelectView,
  hasActiveDoc,
  activeAlertCount,
}) => {
  return (
    <nav
      aria-label="Primary navigation"
      className="w-14 sm:w-16 shrink-0 border-r border-surface-border bg-[#070D19] flex flex-col items-center py-3 gap-1.5 z-10"
    >
      {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
        const isActive = activeView === id;
        return (
          <button
            key={id}
            type="button"
            onClick={() => onSelectView(id)}
            aria-current={isActive ? 'page' : undefined}
            aria-label={label}
            title={label}
            className={`relative w-11 sm:w-12 py-2.5 rounded-lg flex flex-col items-center justify-center gap-1 transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-neural-cyan ${
              isActive
                ? 'bg-cyan-500/12 text-neural-cyan border border-neural-cyan/40'
                : 'text-hud-muted hover:text-hud-primary hover:bg-white/[0.04] border border-transparent'
            }`}
          >
            {isActive && (
              <span
                aria-hidden="true"
                className="absolute -left-1.5 top-2 bottom-2 w-0.5 rounded-r bg-neural-cyan"
              />
            )}
            <Icon className="w-4 h-4 shrink-0" />
            <span className="text-[10px] font-mono leading-none tracking-tight">{label}</span>

            {id === 'docs' && hasActiveDoc && (
              <span
                aria-hidden="true"
                className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-neural-cyan border border-[#070D19]"
              />
            )}

            {id === 'activity' && activeAlertCount > 0 && (
              <span
                aria-label={`${activeAlertCount} due reminders`}
                className="absolute top-1 right-1 min-w-[16px] h-4 px-1 rounded-full bg-accent-thinking text-[#060B14] font-mono text-[9px] font-bold flex items-center justify-center"
              >
                {activeAlertCount > 9 ? '9+' : activeAlertCount}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );
};
