import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, HudError } from '../api';
import { WindowsTiles } from '../components/WindowsTiles';
import type { ControlTarget } from '../types';

const ownerId = 'local-owner';
const tile = (title: string, foreground = false): ControlTarget => ({
  target_id: 'private-target-' + title, app_id: 'private-id', kind: 'window', pid: 123, hwnd: 456,
  window_title: title, process_name: 'example.exe', geometry: null, dpi_scale: 1,
  foreground, selector: null, url: null,
});

afterEach(() => vi.restoreAllMocks());

describe('Windows app inventory', () => {
  it('only reads the selected adapter on explicit click and exposes no native handles or window actions', async () => {
    const targets = [
      ...Array.from({ length: 14 }, (_, index) => tile(`Editor ${index}`)),
      tile('<img src=x onerror=alert(1)>\nForeground', true),
      { ...tile('Not a window'), kind: 'browser' },
      tile('   '),
    ];
    const get = vi.spyOn(api, 'controlTargets').mockResolvedValue({ adapter_id: 'windows', targets });
    const { container } = render(<WindowsTiles enabled ownerId={ownerId} />);
    expect(get).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'List open apps' }));
    const list = await screen.findByRole('list', { name: 'Open Windows apps' });
    expect(get).toHaveBeenCalledExactlyOnceWith('windows');
    expect(within(list).getAllByRole('listitem')).toHaveLength(12);
    expect(list.firstElementChild).toHaveTextContent('<img src=x onerror=alert(1)> Foreground');
    expect(list.firstElementChild).toHaveTextContent('Foreground at scan');
    expect(list.querySelector('img')).toBeNull();
    expect(list.getAttribute('aria-label')).not.toContain('private-target');
    expect(container.innerHTML).not.toContain('private-target');
    expect(container.innerHTML).not.toContain('example.exe');
    expect(within(list).queryByRole('button')).not.toBeInTheDocument();
    expect(within(list).queryByRole('link')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Showing 12 of 15 windows');
    fireEvent.click(screen.getByRole('button', { name: 'Clear windows list' }));
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledTimes(1);
  });

  it('does not display simulator data or retry under another adapter', async () => {
    const get = vi.spyOn(api, 'controlTargets').mockResolvedValue({
      adapter_id: 'simulator', targets: [tile('simulated window')],
    });
    render(<WindowsTiles enabled ownerId={ownerId} />);
    fireEvent.click(screen.getByRole('button', { name: 'List open apps' }));
    expect(await screen.findByText(/No other adapter was used/)).toHaveAttribute('role', 'status');
    expect(screen.queryByText('simulated window')).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledExactlyOnceWith('windows');
  });

  it('represents no usable Windows titles without substituting a result', async () => {
    const get = vi.spyOn(api, 'controlTargets').mockResolvedValue({
      adapter_id: 'windows', targets: [tile('   ')],
    });
    render(<WindowsTiles enabled ownerId={ownerId} />);
    fireEvent.click(screen.getByRole('button', { name: 'List open apps' }));
    expect(await screen.findByText('No titled Windows apps were reported.')).toBeInTheDocument();
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledExactlyOnceWith('windows');
  });

  it('reports the existing plugin gate without enabling the plugin', async () => {
    const get = vi.spyOn(api, 'controlTargets')
      .mockRejectedValue(new HudError('Computer Use is disabled in Plugins.', 'plugin_disabled', 403));
    render(<WindowsTiles enabled ownerId={ownerId} />);
    fireEvent.click(screen.getByRole('button', { name: 'List open apps' }));
    expect(await screen.findByText('Enable Computer Use in Plugins to list open Windows apps.')).toBeInTheDocument();
    expect(get).toHaveBeenCalledExactlyOnceWith('windows');
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
  });

  it('drops in-flight and displayed titles across stop, resume, and owner changes', async () => {
    let finish!: (value: { adapter_id: string; targets: ControlTarget[] }) => void;
    const get = vi.spyOn(api, 'controlTargets')
      .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
      .mockResolvedValueOnce({ adapter_id: 'windows', targets: [tile('Fresh title')] });
    const { rerender } = render(<WindowsTiles enabled ownerId={ownerId} />);
    const listButton = screen.getByRole('button', { name: 'List open apps' });
    fireEvent.click(listButton);
    rerender(<WindowsTiles enabled={false} ownerId={ownerId} />);
    expect(listButton).toBeDisabled();
    rerender(<WindowsTiles enabled ownerId={ownerId} />);
    await act(async () => finish({ adapter_id: 'windows', targets: [tile('Stale title')] }));
    expect(screen.queryByText('Stale title')).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledTimes(1);

    fireEvent.click(listButton);
    expect(await screen.findByText('Fresh title')).toBeInTheDocument();
    rerender(<WindowsTiles enabled ownerId="another-owner" />);
    expect(screen.queryByText('Fresh title')).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledTimes(2);
  });
});
