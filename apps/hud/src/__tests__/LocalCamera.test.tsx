import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { LocalCamera } from '../components/LocalCamera';

function mockCamera() {
  const track = Object.assign(new EventTarget(), { readyState: 'live', stop: vi.fn() });
  const stream = { getTracks: () => [track], getVideoTracks: () => [track], getAudioTracks: () => [] };
  const getUserMedia = vi.fn<() => Promise<unknown>>().mockResolvedValue(stream);
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true, value: { getUserMedia },
  });
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible');
  return { track, stream, getUserMedia };
}

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(navigator, 'mediaDevices');
  vi.restoreAllMocks();
});

describe('private local camera preview', () => {
  it('only requests video after a click and marks it on only once playing', async () => {
    const { getUserMedia, track } = mockCamera();
    const view = render(<LocalCamera enabled />);
    expect(getUserMedia).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Start camera' }));
    expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ audio: false, video: expect.any(Object) }));
    expect(await screen.findByText('Starting camera…')).toBeInTheDocument();
    fireEvent.playing(screen.getByLabelText('Local camera video'));
    expect(screen.getByText('Camera on')).toBeInTheDocument();
    view.rerender(<LocalCamera enabled={false} />);
    expect(track.stop).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Camera off')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Start camera' })).toBeDisabled();
  });

  it('releases a late permission grant after cancel without showing it', async () => {
    const { getUserMedia, track, stream } = mockCamera();
    let grant: (stream: unknown) => void = () => undefined;
    getUserMedia.mockImplementationOnce(() => new Promise((resolve) => { grant = resolve; }));
    render(<LocalCamera enabled />);
    fireEvent.click(screen.getByRole('button', { name: 'Start camera' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel camera' }));
    await act(async () => grant(stream));
    expect(track.stop).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Camera off')).toBeInTheDocument();
  });

  it('reports denial without retrying', async () => {
    const { getUserMedia } = mockCamera();
    getUserMedia.mockRejectedValueOnce(new DOMException('Denied', 'NotAllowedError'));
    render(<LocalCamera enabled />);
    fireEvent.click(screen.getByRole('button', { name: 'Start camera' }));
    expect(await screen.findByText('Camera permission was not granted.')).toBeInTheDocument();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
  });

  it('stops tracks when the tab is hidden and does not reopen them', async () => {
    const { getUserMedia, track } = mockCamera();
    render(<LocalCamera enabled />);
    fireEvent.click(screen.getByRole('button', { name: 'Start camera' }));
    await screen.findByText('Starting camera…');
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    fireEvent(document, new Event('visibilitychange'));
    await waitFor(() => expect(track.stop).toHaveBeenCalledTimes(1));
    expect(screen.getByText('Camera off')).toBeInTheDocument();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
  });
});
