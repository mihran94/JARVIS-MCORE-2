"""Native Windows M-CORE interface. Uses the existing authenticated local API."""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import queue
import re
import threading
import time
from hashlib import sha256
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import quote, urlencode

from .api.auth import CSRF_HEADER, SESSION_COOKIE


class NativeClient:
    def __init__(self, port: int, token: str):
        self.port = port
        self.cookie = self.csrf = ''
        self.call('/auth/bootstrap?' + urlencode({'token': token}), bootstrap=True)
        self.csrf = self.call('/api/session')['csrf_token']

    def call(self, path, body=None, *, bootstrap=False, timeout=12, method=None):
        headers = {'Accept': 'application/json'}
        if self.cookie:
            headers['Cookie'] = self.cookie
        if body is not None:
            headers.update({'Content-Type': 'application/json', CSRF_HEADER: self.csrf})
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        try:
            conn.request(method or ('POST' if body is not None else 'GET'), path,
                         json.dumps(body).encode() if body is not None else None, headers)
            reply = conn.getresponse()
            raw = reply.read(5_242_881)
            if bootstrap:
                cookies = SimpleCookie()
                cookies.load(reply.getheader('Set-Cookie', ''))
                if reply.status != 303 or SESSION_COOKIE not in cookies:
                    raise RuntimeError('Local owner session could not be opened.')
                self.cookie = f'{SESSION_COOKIE}={cookies[SESSION_COOKIE].value}'
                return None
            if len(raw) > 5_242_880:
                raise RuntimeError('Local response was too large.')
            payload = json.loads(raw)
            if reply.status >= 400:
                raise RuntimeError(payload.get('message', 'JARVIS refused the request.'))
            return payload
        finally:
            conn.close()


def available_actions(result, *, now):
    if result.get('task', {}).get('status') != 'WAITING_APPROVAL':
        return []
    return [a for a in result.get('actions', []) if a.get('status') == 'proposed'
            and isinstance(a.get('expires_at'), (int, float)) and a['expires_at'] > now
            and isinstance(a.get('action_id'), str) and a['action_id']
            and isinstance(a.get('action_hash'), str) and len(a['action_hash']) == 64]


def action_review_text(action):
    return '\n'.join(f'{label}: {json.dumps(action.get(field), ensure_ascii=False, indent=2)}'
        for label, field in (('Tool', 'tool_id'), ('Version', 'tool_version'), ('Risk', 'risk'),
        ('Effects', 'effects'), ('Target', 'target'), ('Arguments', 'typed_args'),
        ('Expires (local epoch)', 'expires_at'), ('Action hash', 'action_hash')))


def load_personal_palette(path):
    """Local only: consume fixed color values, never import vendor Python."""
    if not path:
        return None
    try:
        with Path(path).open(encoding='utf-8') as stream:
            data = json.loads(stream.read(4097))
        keys = ('BG', 'PANEL', 'PANEL2', 'BORDER', 'PRI', 'PRI_GHO', 'TEXT_MED', 'WHITE')
        if not isinstance(data, dict) or set(data) != set(keys):
            return None
        if not all(isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value)
                   for value in data.values()):
            return None
        return data
    except (OSError, ValueError):
        return None


def native_build_id():
    digest = sha256()
    for path in sorted(Path(__file__).parent.glob('native_*.py')):
        digest.update(path.name.encode('utf-8') + bytes(1))
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:10]


DEFAULT_NATIVE_PALETTE = {
    'BG': '#06121a', 'WHITE': '#def8fd', 'PRI': '#36d3ec', 'PANEL': '#091921',
    'PANEL2': '#07151f', 'BORDER': '#214857', 'PRI_GHO': '#153b4a', 'TEXT_MED': '#8db7c7',
}


def show(port: int, token: str) -> None:
    import tkinter as tk
    from datetime import datetime
    from tkinter import filedialog, messagebox, ttk

    client = NativeClient(port, token)
    root = tk.Tk()
    root.title('JARVIS M-CORE 2.0')
    root.geometry('1050x690')
    root.minsize(720, 480)
    personal_palette = load_personal_palette(os.environ.get('JARVIS_PERSONAL_MARK_PALETTE'))
    palette = personal_palette or DEFAULT_NATIVE_PALETTE
    background, ink, accent = ((palette['BG'], palette['WHITE'], palette['PRI']) if palette else
                               ('#101a28', '#e3eefc', '#69dce7'))
    surface = palette['PANEL2'] if palette else '#152438'
    root.configure(background=background)
    style = ttk.Style(root)
    style.theme_use('clam' if palette or 'vista' not in style.theme_names() else 'vista')
    if palette:
        style.configure('.', background=palette['PANEL'], foreground=ink,
                        bordercolor=palette['BORDER'], lightcolor=palette['BORDER'],
                        darkcolor=palette['BORDER'], troughcolor=palette['PANEL2'])
        style.configure('TNotebook.Tab', padding=(12, 7), background=surface)
        style.map('TNotebook.Tab', background=[('selected', palette['PRI_GHO'])],
                  foreground=[('selected', accent)])
        style.configure('TEntry', fieldbackground=surface, insertcolor=ink)
        style.map('TCombobox', fieldbackground=[('readonly', surface)],
                  foreground=[('readonly', ink)])
        style.configure('Treeview', background=surface, fieldbackground=surface, foreground=ink)
        style.configure('Treeview.Heading', background=palette['PRI_GHO'], foreground=accent)
        style.configure('TButton', background=palette['PRI_GHO'], padding=(8, 5))
        style.map('TButton', background=[('active', palette['BORDER'])],
                  foreground=[('disabled', palette['TEXT_MED'])])
    head = tk.Frame(root, bg=background, padx=22, pady=10)
    head.pack(fill='x')
    tk.Label(head, text='JARVIS M-CORE 2.0', bg=background, fg=accent,
             font=('Segoe UI', 22, 'bold')).pack(side='left')
    build = native_build_id()
    print(f'JARVIS Native UI build {build}', flush=True)
    clock_text = tk.StringVar()
    clock_label = tk.Label(head, textvariable=clock_text, bg=background, fg=ink,
                           justify='right', font=('Consolas', 11, 'bold'))
    clock_label.pack(side='right')
    def tick_clock():
        clock_text.set(datetime.now().strftime('%H:%M:%S\n%a %d %b %Y'))
        root.after(1000, tick_clock)
    tick_clock()
    status = tk.StringVar(value='Connecting to local backend…')
    tk.Label(head, textvariable=status, bg=background, fg=ink,
             font=('Segoe UI', 10)).pack(side='left', padx=20)

    panes = ttk.Frame(root)
    panes.rowconfigure(0, weight=1)
    telemetry = ttk.Frame(panes, padding=9, width=142)
    main = ttk.Frame(panes, padding=10, width=260)
    side = ttk.Frame(panes, padding=8, width=290)
    for panel in (telemetry, main, side):
        panel.pack_propagate(False)
    telemetry.grid(row=0, column=0, sticky='nsew')
    main.grid(row=0, column=1, sticky='nsew')
    side.grid(row=0, column=2, sticky='nsew')
    panes.columnconfigure(1, weight=3, minsize=250)
    panes.columnconfigure(2, weight=2, minsize=280)
    core_state = tk.StringVar(value='OFFLINE')
    mic_blocked = tk.BooleanVar(value=False)
    resource_meter = None
    protocol = tk.StringVar(value='Local Python workspace')
    ttk.Label(telemetry, text='NAVIGATION', font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(0, 6))
    panel_picker = ttk.Combobox(telemetry, state='readonly', width=14)
    panel_picker.pack(fill='x', pady=(0, 8))
    nav = ttk.Frame(telemetry)
    nav.pack(fill='x')
    if palette:
        ttk.Separator(telemetry).pack(fill='x', pady=9)
        ttk.Label(telemetry, text='SYSTEMS', font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(0, 5))
        resource_meter = tk.Canvas(telemetry, height=119, width=116, background=background, highlightthickness=0)
        resource_meter.pack(anchor='w')
        def draw_resources(values):
            resource_meter.delete('all')
            for (name, value), (x, y) in zip(values, ((28, 27), (85, 27), (28, 84)), strict=False):
                r = 19
                bounds = (x-r, y-r, x+r, y+r)
                resource_meter.create_oval(*bounds, outline=palette['BORDER'], width=3)
                if value is not None:
                    resource_meter.create_arc(*bounds, start=90, extent=-min(359.9,max(0,value)*3.6),
                                              style='arc', outline='#ffb547' if value>=85 else accent,
                                              width=3)
                resource_meter.create_text(x, y, text='--' if value is None else f'{value:.0f}%',
                                           fill=ink, font=('Segoe UI', 8, 'bold'))
                resource_meter.create_text(x, y+24, text=name, fill=ink, font=('Segoe UI', 7))
        draw_resources((('CPU',None),('MEMORY',None),('DISK',None)))
    ttk.Label(main, text='Core', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    core_canvas = None
    motion = tk.StringVar(value='Full')
    core_colour = tk.StringVar(value='Cyan')
    def wave_source():
        return ()
    mic_peaks = ()
    mic_listening = False

    def update_mic_meter(listening, peaks):
        nonlocal mic_peaks, mic_listening
        mic_listening = listening
        mic_peaks = tuple(p if i % 2 == 0 else -p for i, p in enumerate(peaks))
        update_mic_button()

    def visible_core_state():
        base = core_state.get()
        if base != 'READY':
            return base
        return 'MUTED' if mic_blocked.get() else 'LISTENING' if mic_listening else base
    def set_wave_source(source):
        nonlocal wave_source
        wave_source = source
    log = tk.Text(side, bg=surface, fg=ink, relief='flat', wrap='word',
                  padx=12, pady=10, font=('Segoe UI', 11), state='disabled', width=40, height=3)
    if palette:
        from .native_hologram import attach_hologram
        core_canvas = attach_hologram(main, background=background, palette=palette, state=visible_core_state, build=build, motion=lambda: {'Full': 1.0, 'Calm': .35, 'Still': 0.0}[motion.get()],
                                      core_colour=lambda: {'Cyan': palette['PRI'], 'Blue': '#69aaff',
                                                           'Violet': '#b098ff'}[core_colour.get()],
                                      waveform=lambda: mic_peaks if mic_listening else wave_source())
        core_canvas.configure(height=190)
    else:
        ttk.Label(main, text=f'Build {build} | Fallback: theme unavailable').pack(anchor='w')
    command = ttk.Frame(side)
    command.pack(side='bottom', fill='x')
    ttk.Label(side, text='COMMUNICATIONS  /  LOG', font=('Segoe UI', 12, 'bold')).pack(anchor='w', pady=(8, 3))
    ttk.Label(command, text='COMMAND  /  INPUT', font=('Segoe UI', 10, 'bold')).pack(side='top', anchor='w')
    log.configure(state='normal')
    log.insert('1.0', 'Type a command or question.\n')
    log.configure(state='disabled')
    log.pack(fill='both', expand=True, pady=(0, 6))
    file_status = tk.StringVar(value='No file loaded')
    def choose_path(folder=False):
        selected = filedialog.askdirectory(parent=root) if folder else filedialog.askopenfilename(parent=root)
        if selected:
            file_status.set(f'{Path(selected).name} (selected only)')
    chooser = ttk.Frame(command)
    chooser.pack(side='top', fill='x', pady=(3, 0))
    ttk.Button(chooser, text='Choose file', command=choose_path).pack(side='left', padx=(0, 4))
    ttk.Button(chooser, text='Choose folder', command=lambda: choose_path(True)).pack(side='left')
    from .native_file_drop import attach_file_drop, drop_label
    drop_target = tk.Label(command, text='Drag one file or folder here', bg=surface, fg=ink,
                           relief='groove', anchor='w', padx=8, pady=3)
    drop_target.pack(side='top', fill='x', pady=(3, 0))
    def receive_drop(paths):
        if root.grab_current() is None:
            file_status.set(drop_label(paths))
    try:
        detach_drop = attach_file_drop(drop_target, receive_drop)
    except (OSError, tk.TclError):
        detach_drop = None
    if detach_drop is None:
        drop_target.destroy()
    ttk.Label(command, textvariable=file_status, wraplength=220).pack(side='top', anchor='w')

    workspace_hidden = False
    def resize_core(event=None):
        if (event is None or event.widget is root) and core_canvas is not None:
            height = (max(140, main.winfo_height() - 34) if workspace_hidden else
                      min(320, max(132, round((root.winfo_height() - 460) * .47) + 132)))
            if int(core_canvas.cget('height')) != height:
                core_canvas.configure(height=height)
    root.bind('<Configure>', resize_core, add='+')
    entry = ttk.Entry(command, font=('Segoe UI', 11))
    entry.pack(side='left', fill='x', expand=True, padx=(0, 6), ipady=5)
    workspace_bar = ttk.Frame(main)
    workspace_bar.pack(fill='x', pady=(4, 0))
    workspace_title = tk.StringVar(value='Workspace')
    ttk.Label(workspace_bar, textvariable=workspace_title, font=('Segoe UI', 11, 'bold')).pack(side='left')
    style.layout('Workspace.TNotebook.Tab', [])
    style.configure('Workspace.TNotebook.Tab', padding=0)
    tabset = ttk.Notebook(main, width=330, style='Workspace.TNotebook')
    tabset.pack(fill='both', expand=True)
    tasks, camera, activity, settings, plugins, voice_panel, creative = (ttk.Frame(tabset, padding=10) for _ in range(7))
    for label, panel in zip(('Tasks', 'Camera', 'Activity', 'Settings', 'Plugins', 'Voice', 'Creative'),
                            (tasks, camera, activity, settings, plugins, voice_panel, creative), strict=False):
        tabset.add(panel, text=label)
    ttk.Label(tasks, text='TASKS', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    tasklist = ttk.Treeview(tasks, columns=('status',), show='tree headings', selectmode='browse', height=7)
    tasklist.heading('#0', text='Goal')
    tasklist.heading('status', text='Status')
    tasklist.column('#0', width=180, minwidth=70)
    tasklist.column('status', width=94, minwidth=65, stretch=False)
    tasklist.pack(fill='both', expand=True, pady=6)
    details = tk.Text(tasks, height=8, width=28, wrap='word', state='disabled',
                      **({'bg': surface, 'fg': ink} if palette else {}))
    details.pack(fill='both', expand=True)
    review_row = ttk.Frame(tasks)
    review_row.pack(fill='x', pady=(6, 0))
    audit = tk.Text(activity, height=18, width=28, wrap='word', state='disabled',
                    **({'bg': surface, 'fg': ink} if palette else {}))
    audit.pack(fill='both', expand=True)
    voice = tk.StringVar(value='Checking local voice readiness…')
    ttk.Label(settings, text='Gemini Live', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(settings, textvariable=voice, wraplength=240, justify='left').pack(anchor='w', pady=8)
    ttk.Label(settings, text='Billing and Free Tier are not changed here. Open Voice for audio controls.',
              wraplength=250, justify='left').pack(anchor='w', pady=4)
    plugin_list = ttk.Frame(plugins)
    plugin_list.pack(fill='both', expand=True)
    footer = ttk.Frame(root, padding=(22, 3, 22, 12))
    head.pack_forget()
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    head.grid(row=0, column=0, sticky='ew')
    panes.grid(row=1, column=0, sticky='nsew', padx=20, pady=(0, 10))
    footer.grid(row=2, column=0, sticky='ew')
    dock = ttk.Frame(root, padding=(22, 0, 22, 4))
    dock.grid(row=3, column=0, sticky='ew')
    ttk.Label(footer, textvariable=protocol, foreground=accent if palette else '#215369').pack(side='left')
    def credits():
        detail = f'JARVIS M-CORE 2.0 | Build {build}\nNative Windows desktop.'
        if personal_palette:
            detail += ('\n\nPersonal theme palette: MARK 58 - JARVIS, © 2026 FatihMakes.\n'
                       'CC BY-NC 4.0: creativecommons.org/licenses/by-nc/4.0/')
        messagebox.showinfo('About JARVIS M-CORE 2.0', detail, parent=root)
    ttk.Button(settings, text='About', command=credits).pack(anchor='w', pady=(0, 5))
    out = queue.Queue()
    pending_refresh = False
    backend_enabled = False
    stop_guard = {'latched': False, 'pending': False, 'resume': False, 'epoch': 0}
    previous_tab = ''
    task_review = None
    review_active = False

    def enabled():
        return backend_enabled

    def audio_enabled():
        return enabled() and not mic_blocked.get()

    def write(widget, text, clear=False):
        widget.configure(state='normal')
        if clear:
            widget.delete('1.0', 'end')
        widget.insert('end', text + '\n')
        widget.see('1.0' if clear else 'end')
        widget.configure(state='disabled')

    def request(method, callback, failure=None):
        def work():
            try:
                out.put((callback, method(), None))
            except Exception:
                out.put((failure, None, 'Request unavailable or refused by the local backend.'))
        threading.Thread(target=work, daemon=True).start()

    def drain():
        while True:
            try:
                callback, value, error = out.get_nowait()
            except queue.Empty:
                break
            if callback:
                callback(value if error is None else error)
            elif error:
                write(log, error)
        root.after(100, drain)

    def update(summary):
        nonlocal pending_refresh, backend_enabled
        pending_refresh = False
        stopped = stop_guard['latched'] or summary.get('stopped') is not False
        backend_enabled = not stopped
        if stopped:
            camera_stop()
            voice_stop()
        if summary.get('stopped') is True:
            execution_status = 'Execution stopped'
        elif stopped:
            execution_status = 'Stop unconfirmed | New tasks blocked'
        else:
            execution_status = 'Execution enabled'
        status.set('Backend online  |  ' + execution_status)
        send_button.configure(state='disabled' if stopped else 'normal')
        rows = summary.get('tasks', [])[:35]
        states = {row.get('status') for row in rows}
        core_state.set('STOPPED' if stopped else 'RUNNING' if 'RUNNING' in states else
                       'APPROVAL' if 'WAITING_APPROVAL' in states else 'READY')
        version = summary.get('version')
        protocol.set('JARVIS M-CORE 2.0' + (f'  |  Protocol {version}' if version else ''))
        for row in rows:
            key = row.get('task_id')
            if not key:
                continue
            values = dict(text=row.get('goal', 'Task'), values=(row.get('status', 'Unknown'),))
            if tasklist.exists(key):
                tasklist.item(key, **values)
            else:
                tasklist.insert('', 'end', iid=key, **values)
        keep = {r.get('task_id') for r in rows}
        for key in tasklist.get_children():
            if key not in keep:
                tasklist.delete(key)

    def offline(_error):
        nonlocal pending_refresh, backend_enabled
        pending_refresh = False
        backend_enabled = False
        core_state.set('OFFLINE')
        if mic_listening:
            local_invalidate()
        camera_stop()
        voice_stop()
        send_button.configure(state='disabled')
        status.set('Local backend not responding')

    def refresh():
        nonlocal pending_refresh
        if not pending_refresh:
            pending_refresh = True
            request(lambda: client.call('/api/status'), update, offline)
        root.after(3500, refresh)

    def submit(event=None):
        if send_button.instate(('disabled',)):
            return
        text = entry.get().strip()
        if not text:
            return
        write(log, 'You: ' + text)
        entry.delete(0, 'end')
        request(lambda: client.call('/api/tasks', {'goal': text, 'locale': 'auto'}),
                lambda result: write(log, 'Task: ' + str(result.get('task', {}).get('status', 'Submitted'))))

    def select(_event=None):
        nonlocal task_review
        task_review = None
        review_button.configure(state='disabled')
        run_button.configure(state='disabled')
        selection = tasklist.selection()
        if not selection:
            return
        key = selection[0]
        def display(result):
            nonlocal task_review
            if tasklist.selection() != (key,):
                return
            task = result.get('task', {})
            task_review = result
            if enabled() and available_actions(result, now=time.time()):
                review_button.configure(state='normal')
            if enabled() and task.get('status') == 'QUEUED':
                run_button.configure(state='normal')
            lines = [task.get('goal', 'Task'), 'Status: ' + str(task.get('status', 'Unknown'))]
            if task.get('reason') or task.get('block_reason'):
                lines.append(str(task.get('reason') or task['block_reason']))
            for action in result.get('actions', []):
                summary = str(action.get('tool_id', 'Step')) + ' — ' + str(action.get('status', 'Unknown'))
                reason = action.get('reason') or action.get('error')
                lines.append(summary + (': ' + str(reason) if reason else ''))
                result_data = action.get('result')
                if isinstance(result_data, dict) and result_data.get('output') is not None:
                    lines.append(json.dumps(result_data['output'], ensure_ascii=False, indent=2)[:3600])
            write(details, '\n'.join(lines), clear=True)
        request(lambda: client.call('/api/tasks/' + quote(key, safe='')), display)

    def review():
        nonlocal review_active
        if not task_review or not enabled() or review_active:
            return
        actions = available_actions(task_review, now=time.time())
        if not actions:
            select()
            return
        action = actions[0]
        review_active = True
        dialog = tk.Toplevel(root)
        dialog.title('Review exact action')
        dialog.geometry('590x475')
        dialog.transient(root)
        dialog.grab_set()
        ttk.Label(dialog, text='Only this action. It will not run automatically.',
                  wraplength=440).pack(anchor='w', padx=12, pady=8)
        text = tk.Text(dialog, wrap='word', padx=10, pady=8)
        text.pack(fill='both', expand=True, padx=10)
        write(text, action_review_text(action), clear=True)
        buttons = ttk.Frame(dialog, padding=10)
        buttons.pack(fill='x')
        def finish():
            nonlocal review_active
            review_active = False
            dialog.destroy()
        def decide(approve):
            if not enabled() or time.time() >= action['expires_at']:
                finish()
                write(log, 'Approval expired or execution stopped.')
                select()
                return
            address = '/api/actions/' + quote(action['action_id'], safe='')
            body = {'action_hash': action['action_hash']} if approve else {}
            finish()
            review_button.configure(state='disabled')
            def done(result):
                write(log, 'Approval decision saved. Task: ' + str(result.get('task', {}).get('status')))
                select()
            request(lambda: client.call(address + ('/approve' if approve else '/deny'), body), done,
                    lambda error: (write(log, error), select()))
        ttk.Button(buttons, text='Cancel', command=finish).pack(side='right')
        ttk.Button(buttons, text='Deny', command=lambda: decide(False)).pack(side='right', padx=5)
        ttk.Button(buttons, text='Approve exact action', command=lambda: decide(True)).pack(side='right')
        ttk.Button(buttons, text='Emergency Stop', command=lambda: (finish(), stop())).pack(side='left')
        dialog.protocol('WM_DELETE_WINDOW', finish)
        dialog.bind('<Escape>', lambda _event: finish())

    def run_selected():
        if not enabled() or not task_review or task_review.get('task', {}).get('status') != 'QUEUED':
            return
        selection = tasklist.selection()
        if not selection or selection[0] != task_review.get('task', {}).get('task_id'):
            return
        run_button.configure(state='disabled')
        request(lambda: client.call('/api/tasks/' + quote(selection[0], safe='') + '/run', {}),
                lambda result: (write(log, 'Task: ' + str(result.get('task', {}).get('status'))), select()),
                lambda error: (write(log, error), select()))

    def render_plugins(result):
        for widget in plugin_list.winfo_children():
            widget.destroy()
        for row in result.get('plugins', []):
            key, label = row.get('id', ''), row.get('name', 'Plugin')
            on = row.get('enabled') is True
            group = ttk.LabelFrame(plugin_list, text=label, padding=8)
            group.pack(fill='x', pady=5)
            ttk.Label(group, text=('Enabled' if on else 'Disabled') + '  |  ' + row.get('description', ''),
                      wraplength=250, justify='left').pack(anchor='w')
            def change(key=key, label=label, on=on):
                if not on and (not enabled() or not messagebox.askyesno(
                    'Enable plugin?', f'Enable {label}? This does not grant any control session.', parent=root)):
                    return
                request(lambda: client.call('/api/plugins/' + quote(key, safe=''), {'enabled': not on},
                                            method='PUT'), render_plugins)
            ttk.Button(group, text='Disable' if on else 'Enable', command=change).pack(anchor='w', pady=(5, 0))
            if on and key == 'dot-handoff':
                ttk.Button(group, text='Prepare Dot draft', command=dot_draft).pack(anchor='w', pady=4)

    def dot_draft():
        if not enabled():
            return
        dialog = tk.Toplevel(root)
        dialog.title('Dot Handoff | Draft only')
        dialog.geometry('590x475')
        dialog.transient(root)
        fields = ttk.Frame(dialog, padding=12)
        fields.pack(fill='x')
        link, goal = tk.StringVar(), tk.StringVar()
        for label, variable in (('Your ChatGPT Dot conversation link', link), ('What should Dot help with?', goal)):
            ttk.Label(fields, text=label).pack(anchor='w')
            ttk.Entry(fields, textvariable=variable).pack(fill='x', pady=(2, 8))
        ttk.Label(fields, text='Nothing is sent. Review and copy the draft yourself.').pack(anchor='w')
        draft = tk.Text(dialog, wrap='word', height=10, state='disabled')
        draft.pack(fill='both', expand=True, padx=12, pady=6)
        def preview():
            if not enabled() or not link.get().strip() or not goal.get().strip():
                return
            body = {'link': link.get().strip(), 'goal': goal.get().strip()}
            def got(result):
                if dialog.winfo_exists():
                    if result.get('sent') is False and isinstance(result.get('text'), str):
                        write(draft, result['text'], clear=True)
                    else:
                        write(draft, 'No draft was prepared.', clear=True)
            request(lambda: client.call('/api/dot/preview', body), got,
                    lambda error: write(draft, error, clear=True) if dialog.winfo_exists() else None)
        ttk.Button(fields, text='Preview draft', command=preview).pack(anchor='w', pady=5)

    def tab_changed(_event=None):
        nonlocal previous_tab
        tab = tabset.select()
        if previous_tab == str(camera) and tab != str(camera):
            camera_stop()
        if previous_tab == str(voice_panel) and tab != str(voice_panel):
            voice_stop()
        if previous_tab == str(local_voice) and tab != str(local_voice):
            local_invalidate()
        previous_tab = tab
        if tab == str(activity):
            def show_audit(result):
                rows = result.get('events', [])
                lines = [f"Audit records: {result.get('count', 0)}"]
                lines.extend(str(row.get('event_type') or row.get('type') or 'Recorded event') for row in rows)
                write(audit, '\n'.join(lines), clear=True)
            request(lambda: client.call('/api/audit?limit=20'), show_audit)
        elif tab == str(settings):
            request(lambda: client.call('/api/gemini/status'),
                    lambda result: voice.set('Local Free Tier record matches.' if result.get('ready')
                                             else 'Local Free Tier record is unconfirmed.'),
                    voice.set)
            refresh_providers()
        elif tab == str(plugins):
            request(lambda: client.call('/api/plugins'), render_plugins)
        elif tab == str(voice_panel):
            voice_refresh()
        elif tab == str(local_voice):
            local_refresh()
        elif tab in workspace_tabs:
            workspace_tabs[tab]()

    def stop():
        nonlocal backend_enabled
        backend_enabled = False
        stop_guard['latched'] = stop_guard['pending'] = True
        stop_guard['epoch'] += 1
        epoch = stop_guard['epoch']
        core_state.set('STOPPED')
        local_invalidate()
        camera_stop()
        voice_stop()
        send_button.configure(state='disabled')
        review_button.configure(state='disabled')
        run_button.configure(state='disabled')
        status.set('Interrupting | New tasks blocked')
        def stopped(ok):
            if stop_guard['epoch'] != epoch:
                return
            stop_guard['pending'] = False
            status.set('Execution stopped' if ok else 'Stop unconfirmed | New tasks blocked')
            write(log, 'Emergency Stop confirmed.' if ok else 'Stop could not be confirmed. Retry Interrupt.')
        request(lambda: client.call('/api/emergency-stop', {}),
                lambda _result: stopped(True), lambda _error: stopped(False))

    def resume():
        if enabled() or stop_guard['pending'] or stop_guard['resume']:
            return
        if not messagebox.askyesno('Resume JARVIS?',
                'Allow new tasks again? This does not retry old tasks.', parent=root):
            return
        epoch = stop_guard['epoch']
        stop_guard['resume'] = True
        def resumed(_result):
            stop_guard['resume'] = False
            if stop_guard['epoch'] != epoch:
                stop()
                return
            stop_guard['latched'] = False
            write(log, 'Execution resumed. Enter a new task.')
        def resume_failed(_error):
            stop_guard['resume'] = False
            write(log, 'Resume could not be confirmed.')
        request(lambda: client.call('/api/emergency-resume', {}), resumed, resume_failed)

    send_button = ttk.Button(command, text='Send', command=submit, state='disabled')
    send_button.pack(side='right')
    dock_row = ttk.Frame(dock)
    dock_row.pack(anchor='center')
    def dock_control(label, glyph, action):
        item = tk.Canvas(dock_row, width=70, height=48, background=background,
                         highlightthickness=1, highlightbackground=background,
                         highlightcolor=accent, cursor='hand2', takefocus=True)
        item.create_oval(21, 1, 49, 29, fill=surface, outline=accent, tags='face')
        item.create_text(35, 15, text=glyph, fill=accent, font=('Segoe UI Symbol', 12, 'bold'))
        item.create_text(35, 39, text=label, fill=ink, font=('Segoe UI', 8, 'bold'))
        item.bind('<Button-1>', lambda _event: (item.focus_set(), action()))
        item.bind('<Return>', lambda _event: action())
        item.bind('<space>', lambda _event: action())
        item.bind('<Enter>', lambda _event: item.itemconfigure('face', width=2))
        item.bind('<Leave>', lambda _event: item.itemconfigure('face', width=1))
        item.pack(side='left')
    for label, glyph, page in (('SETUP', '+', settings), ('CONTROLS', '=', 'Controls'),
                               ('LOOK', 'O', 'Appearance'), ('PLUGINS', '#', plugins), ('MEMORY', 'M', 'Memory')):
        dock_control(label, glyph, lambda p=page: open_panel(panel_names.get(p, p)))
    dock_control('SCREEN', '[ ]',
                 lambda: root.attributes('-fullscreen', not root.attributes('-fullscreen')))
    review_button = ttk.Button(review_row, text='Review approval', command=review, state='disabled')
    review_button.pack(side='left')
    run_button = ttk.Button(review_row, text='Run task', command=run_selected, state='disabled')
    run_button.pack(side='left', padx=5)
    camera_stop = voice_refresh = voice_mute = lambda: None
    def voice_stop(**_options):
        return None
    try:
        from .native_camera import attach_camera
        camera_stop = attach_camera(camera, root, enabled)
    except ModuleNotFoundError as exc:
        if exc.name != 'jarvis.native_camera':
            raise
        ttk.Label(camera, text='Camera is off. Native preview is not available.').pack(anchor='w')
    try:
        from .native_voice import attach_voice
        voice_refresh, voice_stop, voice_mute = attach_voice(voice_panel, root, client, audio_enabled, lambda value: write(log, value),
                                                        on_player=set_wave_source)
    except ModuleNotFoundError as exc:
        if exc.name != 'jarvis.native_voice':
            raise
        ttk.Label(voice_panel, text='Native voice is not available.').pack(anchor='w')
    from .native_local_voice import attach_local_voice
    local_voice = ttk.Frame(tabset, padding=10)
    tabset.add(local_voice, text='Local Voice')
    def review_local(text):
        if entry.get().strip():
            return False
        entry.insert(0, text)
        entry.focus_set()
        return True
    local_refresh, local_invalidate, local_cancel = attach_local_voice(
        local_voice, root, client, request, audio_enabled,
        lambda: tabset.select() == str(local_voice), review_local, on_meter=update_mic_meter)
    from .native_workspace import attach_workspace
    workspace_tabs = attach_workspace(tabset, client, request, write, enabled, colours=palette)
    from .native_operations import attach_operations
    workspace_tabs.update(attach_operations(tabset, root, client, request, write, enabled, colours=palette))
    from .native_provider_settings import attach_provider_settings
    refresh_providers = attach_provider_settings(settings, root, client, request, write, enabled, colours=palette)
    from .native_creative import attach_creative
    workspace_tabs[str(creative)] = attach_creative(creative, root, client, request, write, enabled, colours=palette)
    def desktop_shortcuts(event):
        if event.widget.winfo_toplevel() != root or root.grab_current() is not None:
            return None
        if event.keysym == 'F11':
            root.attributes('-fullscreen', not root.attributes('-fullscreen'))
        elif event.keysym == 'F4':
            toggle_global_mic()
        elif event.keysym == 'Escape':
            if root.attributes('-fullscreen'):
                root.attributes('-fullscreen', False)
            elif tabset.select() == str(local_voice):
                local_cancel()
            else:
                voice_stop(leave=False)
        return 'break'

    for sequence in ('<F4>', '<F11>', '<Escape>'):
        root.bind(sequence, desktop_shortcuts)
    entry.bind('<Return>', submit)
    tasklist.bind('<<TreeviewSelect>>', select)
    controls = ttk.Frame(tabset, padding=10)
    tabset.add(controls, text='Controls')
    ttk.Label(controls, text='CONTROLS', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    options = ttk.Frame(controls)
    options.pack(anchor='w', pady=(5, 0))
    ttk.Button(options, text='Local Voice', command=lambda: open_panel(local_voice)).grid(row=0, column=0, sticky='w')
    ttk.Button(options, text='Gemini Live', command=lambda: open_panel(voice_panel)).grid(row=0, column=1, sticky='w')
    ttk.Button(options, text='Resume execution', command=resume).grid(row=1, column=0, columnspan=2, sticky='w')
    appearance = ttk.Frame(tabset, padding=10)
    tabset.add(appearance, text='Appearance')
    ttk.Label(appearance, text='APPEARANCE', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    look_options = ttk.Frame(appearance)
    look_options.pack(anchor='w', pady=(5, 0))
    for index, (text, control, variants) in enumerate((
        ('Motion', motion, ('Full', 'Calm', 'Still')),
        ('Core colour', core_colour, ('Cyan', 'Blue', 'Violet')),
    )):
        ttk.Label(look_options, text=text).grid(row=index, column=0, sticky='w', padx=(0, 6), pady=2)
        ttk.Combobox(look_options, textvariable=control, values=variants,
                     state='readonly', width=10).grid(row=index, column=1, sticky='w', pady=2)
    panel_names = {tabset.tab(tab, 'text'): tab for tab in tabset.tabs()}
    panel_picker.configure(values=tuple(panel_names))
    panel_picker.set(tabset.tab(tabset.select(), 'text'))
    nav_choice = tk.StringVar(value=panel_picker.get())
    for name in ('Tasks', 'News', 'Camera', 'Activity', 'Local Voice', 'Settings'):
        ttk.Radiobutton(nav, text=name, value=name, variable=nav_choice,
                        command=lambda key=name: open_panel(panel_names[key])).pack(anchor='w', fill='x')
    def open_panel(page):
        nonlocal workspace_hidden
        if workspace_hidden:
            workspace_hidden = False
            workspace_bar.pack(fill='x', pady=(4, 0))
            tabset.pack(fill='both', expand=True)
            resize_core()
        tabset.select(page)
        select_panel(None)

    def close_news():
        nonlocal workspace_hidden, previous_tab
        if workspace_hidden or tabset.select() != panel_names.get('News'):
            return
        workspace_hidden = True
        previous_tab = ''
        tabset.pack_forget()
        workspace_bar.pack_forget()
        panel_picker.set('')
        nav_choice.set('')
        resize_core()

    close_news_button = ttk.Button(workspace_bar, text='Close News', command=close_news)
    panel_picker.bind('<<ComboboxSelected>>', lambda _event: open_panel(panel_names[panel_picker.get()]))
    def select_panel(event):
        selected = tabset.select()
        if workspace_hidden or (event is not None and selected == previous_tab):
            return
        if selected:
            label = tabset.tab(selected, 'text')
            panel_picker.set(label)
            nav_choice.set(label)
            workspace_title.set('NEWS' if label == 'News' else 'Workspace')
            if label == 'News':
                close_news_button.pack(side='right')
            else:
                close_news_button.pack_forget()
        tab_changed(event)
    tabset.bind('<<NotebookTabChanged>>', select_panel)

    def close():
        if detach_drop is not None:
            detach_drop()
        local_invalidate()
        camera_stop()
        voice_stop()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW', close)
    voice_buttons = ttk.Frame(command)
    voice_buttons.pack(side='top', fill='x', pady=(2, 0), before=entry)
    def toggle_global_mic():
        mic_blocked.set(not mic_blocked.get())
        local_cancel()
        voice_stop(leave=False)
        update_mic_button()
        if not mic_blocked.get() and tabset.select() == str(voice_panel):
            voice_refresh()
    def update_mic_button():
        if mic_blocked.get():
            mute_button.configure(text='MIC MUTED', style='Muted.TButton')
        elif mic_listening:
            mute_button.configure(text='MIC ACTIVE', style='Listening.TButton')
        else:
            mute_button.configure(text='MIC OFF', style='TButton')

    style.configure('Muted.TButton', foreground='#ff3366')
    style.configure('Listening.TButton', foreground='#62e7a6')
    mute_button = ttk.Button(voice_buttons, text='MIC OFF', command=toggle_global_mic)
    mute_button.pack(side='left', padx=(0, 4))
    style.configure('Interrupt.TButton', foreground='#ff3366')
    ttk.Button(voice_buttons, text='INTERRUPT', style='Interrupt.TButton', command=stop).pack(side='left')
    root.after(80, drain)
    root.after(120, refresh)
    if palette:
        from .native_workspace import disk_percent, percent
        def meters():
            def loaded(data):
                def reading(value):
                    return value if percent(value) != 'Unavailable' else None
                draw_resources((('CPU',reading(data.get('cpu_percent'))),
                                ('MEMORY',reading(data.get('ram_percent'))),
                                ('DISK',reading(disk_percent(data)))))
            request(lambda: client.call('/api/system'), loaded, lambda _error: loaded({}))
            root.after(7000, meters)
        root.after(200, meters)
    entry.focus_set()
    try:
        root.mainloop()
    finally:
        with contextlib.suppress(Exception):
            client.call('/api/auth/logout', {})
