import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, type LocalRoutineSummary } from '../api';
import { DueReminderStrip } from '../components/DueReminderStrip';
import { RoutinesPanel } from '../components/RoutinesPanel';

const recurring: LocalRoutineSummary = {
  schedule_id: 'reminder-id', title: 'Review this reminder', kind: 'reminder', due_at: 1700000000,
  recurrence: 'weekly', can_cancel: true, timezone: 'Europe/Paris', can_mark_seen: true,
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('Owner local repeating reminders', () => {
  it('only writes after the exact recurring choice is reviewed', async () => {
    const save = vi.spyOn(api, 'scheduleLocalReminder').mockResolvedValue(recurring);
    vi.spyOn(api, 'localRoutines').mockResolvedValue({ items: [recurring] });
    const { rerender } = render(<RoutinesPanel enabled />);
    fireEvent.change(screen.getByLabelText('Reminder title'), { target: { value: recurring.title } });
    fireEvent.change(screen.getByLabelText('Time on this PC'), { target: { value: '2030-01-03T08:30' } });
    fireEvent.change(screen.getByLabelText('Repeat'), { target: { value: 'weekly' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review repeating reminder' }));
    expect(save).not.toHaveBeenCalled();
    const group = screen.getByRole('group', { name: 'Review repeating reminder' });
    expect(group).toHaveTextContent(recurring.title);
    expect(group).toHaveTextContent('weekly');
    rerender(<RoutinesPanel enabled={false} />);
    expect(screen.queryByRole('group', { name: 'Review repeating reminder' })).not.toBeInTheDocument();
    rerender(<RoutinesPanel enabled />);
    fireEvent.click(screen.getByRole('button', { name: 'Review repeating reminder' }));
    fireEvent.click(within(screen.getByRole('group', { name: 'Review repeating reminder' }))
      .getByRole('button', { name: 'Confirm repeating reminder' }));
    expect(await screen.findByText('Repeating reminder saved.')).toBeInTheDocument();
    expect(save).toHaveBeenCalledExactlyOnceWith(
      recurring.title, new Date('2030-01-03T08:30').getTime() / 1000, 'weekly',
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    );
  });

  it('acknowledges the exact due occurrence without cancelling the series', async () => {
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    vi.spyOn(api, 'dueLocalReminders').mockResolvedValue({ items: [recurring] });
    const seen = vi.spyOn(api, 'markLocalReminderSeen')
      .mockResolvedValue({ ...recurring, due_at: recurring.due_at + 604800 });
    const cancel = vi.spyOn(api, 'cancelLocalReminder');
    render(<DueReminderStrip enabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Mark this occurrence seen…' }));
    expect(seen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm seen' }));
    expect(seen).toHaveBeenCalledExactlyOnceWith(recurring.schedule_id, recurring.due_at);
    expect(cancel).not.toHaveBeenCalled();
  });
});
