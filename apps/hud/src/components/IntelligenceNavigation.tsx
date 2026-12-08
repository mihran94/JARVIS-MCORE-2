import { useState } from 'react';

const GROUPS = [
  { title: 'Core Command', items: ['Overview', 'AI Intelligence', 'Live Voice', 'Automation', 'Active Missions'] },
  { title: 'Workspaces', items: ['Personal Assistant', 'Applications', 'Coding Agent', 'Files and Workspace', 'Communication', 'News and Research'] },
  { title: 'System & Safety', items: ['System Monitoring', 'Activity History', 'Settings'] },
];

export function IntelligenceNavigation({ onNavigate }: { onNavigate: (label: string) => void }) {
  const [collapsed, setCollapsed] = useState(false);
  const [active, setActive] = useState('Overview');
  return (
    <aside className="intelligence-rail" data-collapsed={collapsed} aria-label="Primary Intelligence Navigation">
      <button type="button" className="btn rail-toggle" aria-expanded={!collapsed}
        aria-label={collapsed ? 'Expand navigation sidebar' : 'Collapse navigation sidebar'}
        onClick={() => setCollapsed(!collapsed)}
      >{collapsed ? '›' : 'Navigation ‹'}</button>
      <nav aria-label="JARVIS workspaces">
        {GROUPS.map(({ title, items }) => (
          <section key={title}>
            {!collapsed && <h2>{title}</h2>}
            {items.map((label) => (
              <button type="button" key={label} title={label} aria-label={'Open ' + label + ' workspace'}
                aria-current={active === label ? 'page' : undefined}
                onClick={() => { setActive(label); onNavigate(label); }}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
                  <rect x="4" y="4" width="16" height="16" rx="3" />
                  <path d="M8 9h8M8 13h8M8 17h4" />
                </svg>
                {!collapsed && <span>{label}</span>}
              </button>
            ))}
          </section>
        ))}
      </nav>
    </aside>
  );
}
