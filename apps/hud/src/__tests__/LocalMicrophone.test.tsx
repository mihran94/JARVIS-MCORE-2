import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { api } from '../api';
import { LocalMicrophone } from '../components/LocalMicrophone';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('only checks hardware after an explicit click, then reports capture closed', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({devices: [{device_id:'mic',name:'Brio'}],preferred_input:'mic'});
  const check = vi.spyOn(api, 'checkMicrophone').mockResolvedValue({device_id:'mic',passed:true,ended_closed:true,provider_calls:0});
  const view = render(<LocalMicrophone enabled />);
  await screen.findByText('Brio');
  expect(check).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', {name:'Test mic and mute locally'}));
  await waitFor(() => expect(check).toHaveBeenCalledWith('mic'));
  await screen.findByText(/Microphone now closed/);
  view.rerender(<LocalMicrophone enabled={false} />);
  expect(screen.getByRole('button')).toBeDisabled();
  view.rerender(<LocalMicrophone enabled />);
  expect(check).toHaveBeenCalledTimes(1);
});

it('does not enumerate or capture while disconnected or stopped', () => {
  const devices = vi.spyOn(api, 'audioDevices');
  const check = vi.spyOn(api, 'checkMicrophone');
  render(<LocalMicrophone enabled={false} />);
  expect(devices).not.toHaveBeenCalled();
  expect(check).not.toHaveBeenCalled();
  expect(screen.getByRole('button')).toBeDisabled();
});
