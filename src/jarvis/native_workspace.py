"""Python desktop panels backed by the existing authenticated local API."""
import math
from datetime import datetime


def reminder_request(title, minutes, now):
    title = title.strip()
    if not title or len(title) > 160:
        raise ValueError('Enter a reminder title of 1–160 characters.')
    try:
        delay = int(minutes.strip())
    except ValueError:
        raise ValueError('Enter a whole number of minutes.') from None
    if not 1 <= delay <= 525600:
        raise ValueError('Choose between 1 minute and 1 year.')
    return {'title': title, 'due_at': now + delay * 60, 'recurrence': 'none'}


def percent(value):
    return f'{value:.0f}%' if type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 100 else 'Unavailable'


def disk_percent(data):
    total, free = data.get('disk_total_bytes'), data.get('disk_free_bytes')
    if type(total) not in (int, float) or type(free) not in (int, float) or not 0 <= free <= total or total <= 0:
        return None
    return 100 * (1 - free / total)


def attach_workspace(notebook, client, request, write, is_enabled, *, colours=None):
    """Return tab-to-refresh callbacks. No feature runs merely on app startup."""
    import time
    import tkinter as tk
    from tkinter import messagebox, ttk

    tab_callbacks = {}
    text_style = {'bg': colours['PANEL2'], 'fg': colours['WHITE']} if colours else {}

    def panel(title, subtitle):
        view = ttk.Frame(notebook, padding=12)
        notebook.add(view, text=title)
        ttk.Label(view, text=subtitle, wraplength=310, justify='left').pack(anchor='w', pady=(0, 7))
        return view

    def results(view):
        content = tk.Text(view, height=10, width=30, wrap='word', padx=8, pady=8,
                          state='disabled', **text_style)
        scrollbar = ttk.Scrollbar(view, command=content.yview)
        content.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        content.pack(fill='both', expand=True)
        return content

    def show_if_current(view, output, formatter):
        return lambda data: write(output, formatter(data), clear=True) if notebook.select() == str(view) else None

    def put_error(output):
        return lambda error: write(output, str(error), clear=True)

    system = panel('System', 'Live system status from this PC.')
    system_bar = ttk.Frame(system)
    system_bar.pack(fill='x')
    system_text = results(system)

    def format_system(data):
        return '\n'.join((f"Platform: {data.get('platform') or 'Unavailable'}",
                          f"CPU: {percent(data.get('cpu_percent'))}",
                          f"Memory: {percent(data.get('ram_percent'))}",
                          f"Disk: {percent(disk_percent(data))}"))

    def refresh_system():
        request(lambda: client.call('/api/system'), show_if_current(system, system_text, format_system), put_error(system_text))
    ttk.Button(system_bar, text='Refresh', command=refresh_system).pack(anchor='w', pady=(0, 6))
    tab_callbacks[str(system)] = refresh_system

    news = panel('News', 'Cached headlines only until you click Refresh.')
    news_bar = ttk.Frame(news)
    news_bar.pack(fill='x')
    news_text = results(news)

    def format_news(data):
        titles = [str(x['headline']) for x in data.get('items', [])[:15] if isinstance(x, dict) and x.get('headline')]
        return '\n\n'.join(titles) if titles else 'No cached headlines.'

    def refresh_news(use_network=False):
        if use_network and not is_enabled():
            write(news_text, 'Refresh unavailable while execution is stopped.', clear=True)
            return
        path, body = ('/api/news/refresh', {}) if use_network else ('/api/news', None)
        request(lambda: client.call(path, body), show_if_current(news, news_text, format_news), put_error(news_text))
    ttk.Button(news_bar, text='Refresh public news', command=lambda: refresh_news(True)).pack(anchor='w', pady=(0, 6))
    tab_callbacks[str(news)] = refresh_news

    memory = panel('Memory', 'Private notes stay in this profile. Nothing is sent to a provider.')
    controls = ttk.Frame(memory)
    controls.pack(fill='x')
    memory_text = results(memory)
    value = ttk.Entry(controls)
    value.pack(side='left', fill='x', expand=True)

    def list_notes(search=False):
        term = value.get().strip() if search else ''
        path, body = ('/api/memory/notes/search', {'query': term}) if term else ('/api/memory/notes', None)
        def formatter(data):
            return '\n\n'.join(str(row.get('content', '')) for row in data.get('items', [])) or 'No notes found.'
        request(lambda: client.call(path, body), show_if_current(memory, memory_text, formatter), put_error(memory_text))

    def save_note():
        note = value.get().strip()
        if not is_enabled() or not note or len(note) > 4000:
            return
        def stored(_response):
            if value.get().strip() == note:
                value.delete(0, 'end')
            list_notes()
        request(lambda: client.call('/api/memory/notes', {'content': note}), stored, put_error(memory_text))
    ttk.Button(controls, text='Search', command=lambda: list_notes(True)).pack(side='left', padx=4)
    ttk.Button(controls, text='Save as note', command=save_note).pack(side='left', padx=4)
    tab_callbacks[str(memory)] = list_notes

    routines = panel('Reminders', 'One-time reminders appear here while JARVIS is open.')
    controls = ttk.Frame(routines)
    controls.pack(fill='x')
    routine_text = results(routines)
    title = ttk.Entry(controls)
    title.pack(fill='x', pady=(0, 5))
    row = ttk.Frame(controls)
    row.pack(fill='x', pady=(0, 6))
    ttk.Label(row, text='Minutes from now').pack(side='left')
    delay = ttk.Entry(row, width=7)
    delay.insert(0, '10')
    delay.pack(side='left', padx=5)

    def schedule_lines(data):
        output = []
        for item in data.get('items', []):
            try:
                when = datetime.fromtimestamp(item['due_at'])
            except (KeyError, ValueError, OSError, TypeError, OverflowError):
                continue
            prefix = 'Due • ' if when.timestamp() <= time.time() else ''
            output.append(f"{prefix}{when:%d %b %H:%M}  {item.get('title', 'Reminder')}")
        return '\n'.join(output) or 'No scheduled reminders.'

    def list_routines():
        request(lambda: client.call('/api/scheduler/local-routines'),
                show_if_current(routines, routine_text, schedule_lines), put_error(routine_text))

    def save_reminder():
        if not is_enabled():
            return
        try:
            body = reminder_request(title.get(), delay.get(), time.time())
        except ValueError as exc:
            write(routine_text, str(exc), clear=True)
            return
        if not messagebox.askyesno('Save local reminder?', body['title'], parent=notebook):
            return
        def saved(_response):
            if title.get().strip() == body['title']:
                title.delete(0, 'end')
            list_routines()
        request(lambda: client.call('/api/scheduler/local-routines', body), saved, put_error(routine_text))
    ttk.Button(row, text='Save reminder', command=save_reminder).pack(side='left')
    ttk.Button(row, text='Refresh', command=list_routines).pack(side='left', padx=4)
    tab_callbacks[str(routines)] = list_routines
    return tab_callbacks
