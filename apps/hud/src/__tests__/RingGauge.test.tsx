import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { RingGauge } from '../components/RingGauge';

function gauge(container: HTMLElement) {
  return container.querySelectorAll('.ring-gauge-segment');
}

describe('the ring gauge', () => {
  it('draws a dial of 27 segments', () => {
    const { container } = render(<RingGauge label="CPU" value={40} />);
    expect(gauge(container)).toHaveLength(27);
  });

  it('lights the segments up to the value', () => {
    const { container } = render(<RingGauge label="CPU" value={50} />);
    const lit = Array.from(gauge(container)).filter((node) => node.getAttribute('data-lit') === 'true');
    expect(lit).toHaveLength(14);
  });

  it('shows the figure in the middle and the label in the mouth', () => {
    render(<RingGauge label="MEM" value={42} />);
    expect(screen.getByText('42%')).toBeInTheDocument();
    expect(screen.getByText('MEM')).toBeInTheDocument();
  });

  it('turns amber from 85 %', () => {
    const { container } = render(<RingGauge label="CPU" value={85} />);
    expect(container.querySelector('.ring-gauge')).toHaveAttribute('data-tone', 'warn');
  });

  it('stays plain below 85 %', () => {
    const { container } = render(<RingGauge label="CPU" value={84} />);
    expect(container.querySelector('.ring-gauge')).toHaveAttribute('data-tone', 'normal');
  });

  it('lights nothing and says N/A when it has no reading', () => {
    const { container } = render(<RingGauge label="GPU" value={null} />);
    const lit = Array.from(gauge(container)).filter((node) => node.getAttribute('data-lit') === 'true');
    expect(lit).toHaveLength(0);
    expect(container.querySelector('.ring-gauge')).toHaveAttribute('data-value', 'none');
    expect(screen.getByText('N/A')).toBeInTheDocument();
    expect(container.querySelector('.ring-gauge-glow')).toBeNull();
  });

  it('names the reading for anyone who cannot see it', () => {
    render(<RingGauge label="DISK" value={12} />);
    expect(screen.getByRole('img', { name: 'DISK: 12%' })).toBeInTheDocument();
  });

  it('takes a figure other than the percentage', () => {
    render(<RingGauge label="DISK" value={60} text="120.0 GiB" />);
    expect(screen.getByText('120.0 GiB')).toBeInTheDocument();
  });

  it('carries a note under the label', () => {
    render(<RingGauge label="DISK" value={45} detail="225.1 GiB" />);
    expect(screen.getByText('225.1 GiB')).toBeInTheDocument();
    expect(screen.getByText('45%')).toBeInTheDocument();
  });
});
