import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { HudDock } from '../components/HudDock';
import type { DockDrawerId } from '../design/dock';

function renderDock(overrides: Partial<React.ComponentProps<typeof HudDock>> = {}) {
  const props = {
    open: null as DockDrawerId | null,
    onOpen: vi.fn(),
    drawers: {
      setup: <p>Setup content</p>,
      look: <p>Look content</p>,
    },
    ...overrides,
  };
  const { container } = render(<HudDock {...props} />);
  return { ...props, container };
}

describe('the dock', () => {
  it('is the six round buttons', () => {
    renderDock();
    for (const id of ['setup', 'controls', 'look', 'plugins', 'memory', 'screen']) {
      expect(screen.getByTestId(`dock-${id}`)).toBeInTheDocument();
    }
  });

  it('writes the word under each button', () => {
    renderDock();
    for (const label of ['SETUP', 'CONTROLS', 'LOOK', 'PLUGINS', 'MEMORY', 'SCREEN']) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it('opens the drawer of the button that was pressed', () => {
    const { onOpen } = renderDock();
    fireEvent.click(screen.getByTestId('dock-setup'));
    expect(onOpen).toHaveBeenCalledWith('setup');
  });

  it('closes the drawer when its own button is pressed again', () => {
    const { onOpen } = renderDock({ open: 'setup' });
    fireEvent.click(screen.getByTestId('dock-setup'));
    expect(onOpen).toHaveBeenCalledWith(null);
  });

  it('shows one drawer at a time', () => {
    const { container } = renderDock({ open: 'look' });
    expect(container.querySelectorAll('.hud-drawer')).toHaveLength(1);
    expect(container.querySelector('.hud-drawer')).toHaveAttribute('data-drawer', 'look');
  });

  it('opens the drawer upward over its own button', () => {
    const { container } = renderDock({ open: 'setup' });
    const slot = container.querySelector('.hud-dock-slot');
    const drawer = container.querySelector('.hud-drawer');
    const button = container.querySelector('.hud-dock-button');
    expect(slot).toContainElement(drawer as HTMLElement);
    expect(slot).toContainElement(button as HTMLElement);
  });

  it('wears the shared frame, like every other pop-up', () => {
    const { container } = renderDock({ open: 'setup' });
    const panel = container.querySelector('.hud-drawer-panel');
    expect(panel).toHaveClass('mc-overlay-frame');
    expect(panel).toHaveAttribute('data-frame-brackets', 'on');
  });

  it('closes the drawer from its own close button', () => {
    const { onOpen } = renderDock({ open: 'setup' });
    fireEvent.click(screen.getByTestId('dock-close-setup'));
    expect(onOpen).toHaveBeenCalledWith(null);
  });

  it('closes the drawer with Escape', () => {
    const { onOpen } = renderDock({ open: 'setup' });
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onOpen).toHaveBeenCalledWith(null);
  });

  it('does not listen for Escape while it is closed', () => {
    const { onOpen } = renderDock();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onOpen).not.toHaveBeenCalled();
  });

  it('says which button is open', () => {
    renderDock({ open: 'memory' });
    expect(screen.getByTestId('dock-memory')).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByTestId('dock-setup')).toHaveAttribute('aria-expanded', 'false');
  });

  it('shows nothing for a drawer with no content', () => {
    const { container } = renderDock({ open: 'plugins' });
    expect(container.querySelectorAll('.hud-drawer')).toHaveLength(0);
  });

  it('shows the live status on the left of the dock', () => {
    renderDock({
      status: [
        { label: 'ENGINE · MOCK', tone: 'ok' },
        { label: 'MIC · MUTED', tone: 'warn' },
      ],
    });
    expect(screen.getByText('ENGINE · MOCK')).toBeInTheDocument();
    expect(screen.getByText('MIC · MUTED')).toBeInTheDocument();
    expect(screen.getByText('ENGINE · MOCK').closest('.hud-dock-status-item')).toHaveAttribute('data-tone', 'ok');
  });

  it('shows the shortcut hints on the right of the dock', () => {
    renderDock({ hints: 'F4 MUTE  ·  F11 FULLSCREEN  ·  ESC INTERRUPT' });
    expect(screen.getByText('F4 MUTE · F11 FULLSCREEN · ESC INTERRUPT')).toBeInTheDocument();
  });

  it('shows no status or hints when there are none', () => {
    const { container } = renderDock();
    expect(container.querySelector('.hud-dock-status')).toBeNull();
    expect(container.querySelector('.hud-dock-hints')).toBeNull();
  });
});
