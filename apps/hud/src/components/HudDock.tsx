import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';

import { DOCK_BUTTONS, nextDrawer, type DockDrawerId } from '../design/dock';
import { OVERLAY_FRAME_CLASS, overlayFrameAttribute } from '../design/overlay';
import { SettingsButton } from './SettingsDialog';

interface HudDockProps {
  /** The drawer the dock is showing, or null when it is closed. */
  open: DockDrawerId | null;
  /** Called with the drawer to show, or null to close. */
  onOpen: (id: DockDrawerId | null) => void;
  /** The content of each drawer. A drawer with no content shows nothing. */
  drawers?: Partial<Record<DockDrawerId, ReactNode>>;
  /** The live status shown on the left of the dock. */
  status?: DockStatusItem[];
  /** The shortcut hints shown on the right of the dock. */
  hints?: string;
  onOpenSettings?: () => void;
}

export interface DockStatusItem {
  /** What the item says, e.g. "ENGINE · MOCK". */
  label: string;
  /** The tone of the dot beside it. */
  tone?: 'ok' | 'warn' | 'muted' | 'accent';
}

/**
 * The dock: the window's foot.
 *
 * A row of round buttons — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN —
 * and a drawer that opens upward over the button that opened it. One drawer at
 * a time: pressing another button replaces the open one rather than stacking
 * a second pop-up on top of it, and pressing the open button closes it.
 *
 * Every drawer wears the same frame as every other pop-up in the HUD.
 */
export function HudDock({ open, onOpen, drawers = {}, status = [], hints, onOpenSettings }: HudDockProps) {
  const drawerRef = useRef<HTMLDivElement>(null);

  // The drawer opens upward over its button, but it never covers the command
  // bar: the emergency stop lives there, and the owner must always be able to
  // press it. Where the drawer would reach that bar, it is fitted above it
  // instead, the way the reference fits a pop-up between the header and the
  // dock.
  useLayoutEffect(() => {
    const drawer = drawerRef.current;
    if (!drawer) return;
    const place = () => {
      drawer.style.bottom = '';
      drawer.style.maxHeight = '';
      const bar = document.querySelector('footer.bottombar');
      const slot = drawer.closest('.hud-dock-slot');
      if (!bar || !slot) return;
      const barBox = bar.getBoundingClientRect();
      const slotBox = slot.getBoundingClientRect();
      const box = drawer.getBoundingClientRect();
      const overlaps = box.right > barBox.left && box.left < barBox.right;
      if (!overlaps) return;
      // The drawer's foot rises to the top of the command bar, and its height
      // is bounded by the space that leaves.
      const raise = Math.max(0, slotBox.top - barBox.top);
      drawer.style.bottom = `calc(100% + ${raise}px)`;
      const workspace = document.querySelector('.mark-workspace');
      const top = workspace ? workspace.getBoundingClientRect().top : 0;
      drawer.style.maxHeight = `${Math.max(8, barBox.top - top - 8)}px`;
    };
    place();
    window.addEventListener('resize', place);
    return () => window.removeEventListener('resize', place);
  }, [open]);

  // A pop-up the owner cannot dismiss with the keyboard is a pop-up they have
  // to hunt for. Escape closes the open drawer and nothing else: the default
  // is prevented so the HUD's voice interrupt, which listens on the same key,
  // does not cut the microphone because the owner closed a drawer.
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        onOpen(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onOpen]);

  return (
    <nav className="hud-dock" aria-label="HUD dock" data-open={open ?? 'none'}>
      {status.length ? (
        <div className="hud-dock-status" role="status">
          {status.map((item) => (
            <span key={item.label} className="hud-dock-status-item" data-tone={item.tone ?? 'accent'}>
              <i className="hud-dock-dot" aria-hidden="true" />
              {item.label}
            </span>
          ))}
        </div>
      ) : null}
      <div className="hud-dock-buttons">
      {DOCK_BUTTONS.map((button) => {
        if (button.id === 'setup' && onOpenSettings) {
          return <div className="hud-dock-slot" key={button.id}>
            <SettingsButton onClick={onOpenSettings} />
          </div>;
        }
        const expanded = open === button.id;
        const content = drawers[button.id];
        return (
          <div className="hud-dock-slot" key={button.id}>
            {expanded && content ? (
              <div className="hud-drawer" data-drawer={button.id} role="dialog" aria-label={button.title} ref={drawerRef}>
                <div className={`hud-drawer-panel ${OVERLAY_FRAME_CLASS}`} {...overlayFrameAttribute()}>
                  <div className="hud-drawer-head">
                    <strong>{button.label}</strong>
                    <button
                      type="button"
                      className="btn small"
                      data-testid={`dock-close-${button.id}`}
                      onClick={() => onOpen(null)}
                    >
                      Close
                    </button>
                  </div>
                  <div className="hud-drawer-body">{content}</div>
                </div>
              </div>
            ) : null}
            <button
              type="button"
              className="hud-dock-button"
              data-testid={`dock-${button.id}`}
              aria-expanded={expanded}
              aria-haspopup="dialog"
              title={button.title}
              onClick={() => onOpen(nextDrawer(open, button.id))}
            >
              <span className="hud-dock-glyph" aria-hidden="true">
                <DockGlyph kind={button.id} />
              </span>
              <span className="hud-dock-label">{button.label}</span>
            </button>
          </div>
        );
      })}
      </div>
      {hints ? <span className="hud-dock-hints">{hints}</span> : null}
    </nav>
  );
}

/** The mark on each round button. */
function DockGlyph({ kind }: { kind: DockDrawerId }) {
  const common = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round' as const };
  return (
    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
      {kind === 'setup' && (
        <g {...common}>
          <path d="M4 8h10M18 8h2M4 16h4M12 16h8" />
          <circle cx="16" cy="8" r="2.2" />
          <circle cx="10" cy="16" r="2.2" />
        </g>
      )}
      {kind === 'controls' && (
        <g {...common}>
          <rect x="4" y="4" width="16" height="16" rx="3" />
          <path d="M8 12h8M12 8v8" />
        </g>
      )}
      {kind === 'look' && (
        <g {...common}>
          <path d="M2.8 12S6.6 5.8 12 5.8 21.2 12 21.2 12 17.4 18.2 12 18.2 2.8 12 2.8 12Z" />
          <circle cx="12" cy="12" r="2.8" />
        </g>
      )}
      {kind === 'plugins' && (
        <g {...common}>
          <path d="M9 4h6v3.2a1.6 1.6 0 1 0 3.2 0V4H21v6h-3.2a1.6 1.6 0 1 0 0 3.2H21V20h-6v-3.2a1.6 1.6 0 1 0-3.2 0V20H3v-6h3.2a1.6 1.6 0 1 0 0-3.2H3V4h6Z" />
        </g>
      )}
      {kind === 'memory' && (
        <g {...common}>
          <path d="M6 3.5h9l3 3V20.5H6Z" />
          <path d="M15 3.5v3h3M9 11h6M9 15h6" />
        </g>
      )}
      {kind === 'screen' && (
        <g {...common}>
          <rect x="3" y="5" width="18" height="11" rx="2" />
          <path d="M9 20h6M12 16v4" />
        </g>
      )}
    </svg>
  );
}
