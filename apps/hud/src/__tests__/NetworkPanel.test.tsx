import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { NetworkPanel } from '../components/NetworkPanel';

const sample = (sampled_at: number, received_bytes: number, sent_bytes: number) => ({
  sampled_at, received_bytes, sent_bytes,
});

describe('NetworkPanel', () => {
  it('uses measured rate deltas and draws separate traffic directions', () => {
    const { rerender, container } = render(<NetworkPanel sample={sample(50, 100, 100)} />);
    expect(screen.getByText('Measuring local traffic…')).toBeVisible();
    rerender(<NetworkPanel sample={sample(55, 5220, 100)} />);
    expect(screen.getByText('1.0 KiB/s')).toBeVisible();
    expect(screen.getByText('0 B/s')).toBeVisible();
    rerender(<NetworkPanel sample={sample(60, 15460, 5220)} />);
    expect(screen.getByText('2.0 KiB/s')).toBeVisible();
    expect(container.querySelectorAll('polyline')).toHaveLength(2);
  });

  it('drops stale rates on counter resets, sampling gaps and lost telemetry', () => {
    const { rerender } = render(<NetworkPanel sample={sample(50, 100, 200)} />);
    rerender(<NetworkPanel sample={sample(55, 300, 600)} />);
    expect(screen.getByText('40 B/s')).toBeVisible();
    rerender(<NetworkPanel sample={sample(60, 10, 20)} />);
    expect(screen.queryByText('40 B/s')).not.toBeInTheDocument();
    expect(screen.getByText('Measuring local traffic…')).toBeVisible();
    rerender(<NetworkPanel sample={sample(90, 300, 900)} />);
    expect(screen.getByText('Measuring local traffic…')).toBeVisible();
    rerender(<NetworkPanel sample={null} />);
    expect(screen.getByText('Local counters unavailable')).toBeVisible();
  });
});
