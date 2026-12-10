"""Native, owner-controlled Creative Workbench for the existing local backend."""
from __future__ import annotations

from urllib.parse import urlencode

from .core.errors import ValidationFailed
from .workbench import MediaHandoff, SavedProject, parse_timeline

EDITORS = {
    'vscode': 'Visual Studio Code', 'notepad': 'Notepad', 'capcut': 'CapCut',
    'aftereffects': 'Adobe After Effects', 'davinci': 'DaVinci Resolve', 'photoshop': 'Adobe Photoshop',
}
BOOKMARK_EDITORS = ('vscode', 'notepad', 'capcut', 'aftereffects')
CAPTION_OUTPUTS = {'capcut': 'captions.srt', 'aftereffects': 'editable-captions.jsx'}


def caption_plan(title, target, timeline):
    """Validate the exact pending request without forwarding it or accessing the filesystem."""
    data = MediaHandoff(title=title, target=target, timeline=timeline)
    cues = parse_timeline(data.timeline)
    filename = CAPTION_OUTPUTS[data.target]
    lines = [
        f'Title: {data.title}',
        f'Editor: {EDITORS[data.target]}',
        f'Output: new folder under the JARVIS workspace editor-handoffs directory / {filename}',
        'The editor will not open. No files are changed until you confirm Export.',
        '',
    ]
    for cue in cues:
        lines.append(f'{cue.start_seconds:.3f}–{cue.end_seconds:.3f} s  {cue.text}')
    return data.model_dump(mode='json'), '\n'.join(lines)


def media_inventory(capability, installed):
    """Do not present a fixture or a detected editor as an exercised live integration."""
    lines = ['Creative capabilities · backend report']
    states = capability.get('capabilities', {})
    for name in ('image_generation', 'video_generation', 'voiceover', 'script_and_storyboard',
                 'ffmpeg_editing', 'subtitles'):
        info = states.get(name, {})
        if not isinstance(info, dict):
            continue
        lines.append(f'{name.replace("_", " ").title()}: {info.get("status", "Not reported")}')
        if info.get('detail'):
            lines.append(str(info['detail']))
    lines.append('')
    lines.append('Installed editors · detection is not an automation test')
    for entry in installed.get('apps', []):
        key = entry.get('app_id')
        if key in EDITORS:
            lines.append(f'{EDITORS[key]}: {"Detected" if entry.get("installed") else "Not detected"}'
                         f' · automation: {entry.get("capability_status", "not reported")}')
    return '\n'.join(lines)


def episode_report(data):
    missing = ', '.join(str(item) for item in data.get('missing_clips', []))
    return '\n'.join((
        str(data.get('title', 'Configured episode')),
        f'Clips present: {data.get("clip_count", 0)}',
        f'Missing or mismatched clips: {missing or "None"}',
        f'Subtitles: {data.get("subtitle_status", "Unknown")}',
        f'Saved editor timeline: {"Matches" if data.get("timeline_matches") else "Not verified"}',
        f'Verified: {"Yes" if data.get("verified") is True else "No"}',
        '',
        'This check did not edit, restore, export or upload the project.',
    ))


def attach_creative(parent, root, client, request, write, is_enabled, *, colours=None):
    """Render the workbench with fixed native controls. Return a read-only refresh callback."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    colours = colours or {}
    ttk.Label(parent, text='Creative Workbench', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    tabs = ttk.Notebook(parent)
    tabs.pack(fill='both', expand=True, pady=(6, 0))
    overview, projects, captions = (ttk.Frame(tabs, padding=8) for _ in range(3))
    for label, page in zip(('Overview', 'Projects', 'Captions'), (overview, projects, captions), strict=False):
        tabs.add(page, text=label)

    def text_widget(page, height, editable=False):
        row = ttk.Frame(page)
        row.pack(fill='both', expand=True, pady=4)
        area = tk.Text(row, height=height, width=28, wrap='word',
                       bg=colours.get('PANEL2', '#ffffff'), fg=colours.get('WHITE', '#142135'),
                       insertbackground=colours.get('WHITE', '#142135'),
                       state='normal' if editable else 'disabled')
        scroll = ttk.Scrollbar(row, orient='vertical', command=area.yview)
        area.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        area.pack(side='left', fill='both', expand=True)
        return area

    inventory = text_widget(overview, 14)
    overview_buttons = ttk.Frame(overview)
    overview_buttons.pack(fill='x')
    overview_busy = False

    def fail_overview(error):
        nonlocal overview_busy
        overview_busy = False
        write(inventory, str(error), clear=True)

    def refresh_overview():
        nonlocal overview_busy
        if overview_busy:
            return
        overview_busy = True

        def loaded(payload):
            nonlocal overview_busy
            overview_busy = False
            write(inventory, media_inventory(*payload), clear=True)

        request(lambda: (client.call('/api/creative/status'), client.call('/api/control/apps')),
                loaded, fail_overview)

    def check_episode():
        nonlocal overview_busy
        if overview_busy or not is_enabled():
            return
        overview_busy = True

        def loaded(payload):
            nonlocal overview_busy
            overview_busy = False
            write(inventory, episode_report(payload), clear=True)

        request(lambda: client.call('/api/workbench/episode/check', timeout=60),
                loaded, fail_overview)

    ttk.Button(overview_buttons, text='Refresh inventory', command=refresh_overview).pack(side='left', padx=(0, 5))
    ttk.Button(overview_buttons, text='Check configured episode', command=check_episode).pack(side='left')

    project_list = ttk.Treeview(projects, columns=('editor',), show='tree headings', height=4, selectmode='browse')
    project_list.heading('#0', text='Saved project')
    project_list.heading('editor', text='Editor')
    project_list.column('#0', width=165, minwidth=65)
    project_list.column('editor', width=108, minwidth=65)
    project_list.pack(fill='x')
    project_note = tk.StringVar(value='Bookmarks do not open, edit or remove project files.')
    ttk.Label(projects, textvariable=project_note, wraplength=295, justify='left').pack(anchor='w', pady=4)
    name = tk.StringVar()
    folder = tk.StringVar()
    editor = tk.StringVar(value='vscode')
    current_projects = []
    projects_busy = False

    def field(page, title, var):
        ttk.Label(page, text=title).pack(anchor='w')
        ttk.Entry(page, textvariable=var).pack(fill='x', pady=(0, 4))

    field(projects, 'Bookmark name', name)
    field(projects, 'Windows folder', folder)
    ttk.Label(projects, text='Preferred editor').pack(anchor='w')
    ttk.Combobox(projects, textvariable=editor, values=BOOKMARK_EDITORS,
                 state='readonly').pack(fill='x', pady=(0, 5))

    def project_failure(error):
        nonlocal projects_busy
        projects_busy = False
        project_note.set(str(error))

    def project_loaded(payload, notice=None):
        nonlocal projects_busy, current_projects
        projects_busy = False
        current_projects = payload.get('projects', [])
        project_list.delete(*project_list.get_children())
        for ix, item in enumerate(current_projects):
            project_list.insert('', 'end', iid=str(ix), text=item['name'],
                                values=(EDITORS.get(item['editor'], item['editor']),))
        if notice:
            project_note.set(notice)

    def refresh_projects():
        nonlocal projects_busy
        if projects_busy:
            return
        projects_busy = True
        request(lambda: client.call('/api/workbench/projects'), project_loaded, project_failure)

    def selected_project():
        sel = project_list.selection()
        return current_projects[int(sel[0])] if sel else None

    def load_project(_event=None):
        item = selected_project()
        if item:
            name.set(item['name'])
            folder.set(item['folder'])
            editor.set(item['editor'])

    def save_project():
        nonlocal projects_busy
        if projects_busy or not is_enabled():
            return
        try:
            item = SavedProject(name=name.get(), folder=folder.get(), editor=editor.get()).model_dump(mode='json')
        except ValueError:
            project_note.set('Enter a bookmark name, an absolute Windows drive path and an editor.')
            return
        if not messagebox.askyesno('Save bookmark', f"Save or update this bookmark?\n\n{item['name']}\n"
                                   f"{item['folder']}\n{EDITORS[item['editor']]}\n\n"
                                   'No project files will be changed.',
                                   parent=root, default='no') or not is_enabled():
            return
        projects_busy = True
        request(lambda: client.call('/api/workbench/projects', item, method='PUT'),
                lambda payload: project_loaded(payload, 'Bookmark saved.'), project_failure)

    def remove_project():
        nonlocal projects_busy
        item = selected_project()
        if projects_busy or not is_enabled() or item is None:
            return
        if not messagebox.askyesno('Remove bookmark', f"Remove only the bookmark for {item['name']}?\n"
                                   'The project folder and files stay where they are.',
                                   parent=root, default='no') or not is_enabled():
            return
        projects_busy = True
        path = '/api/workbench/projects?' + urlencode({'name': item['name']})
        request(lambda: client.call(path, {}, method='DELETE'),
                lambda payload: project_loaded(payload, 'Bookmark removed. No project files changed.'), project_failure)

    bookmark_controls = ttk.Frame(projects)
    bookmark_controls.pack(fill='x')
    for label, action in (('Refresh', refresh_projects), ('Save bookmark', save_project),
                          ('Remove selected', remove_project)):
        ttk.Button(bookmark_controls, text=label, command=action).pack(side='left', padx=(0, 5))
    project_list.bind('<<TreeviewSelect>>', load_project)

    title = tk.StringVar()
    target = tk.StringVar(value='capcut')
    field(captions, 'Timeline title', title)
    ttk.Label(captions, text='Target editor').pack(anchor='w')
    ttk.Combobox(captions, textvariable=target, state='readonly',
                 values=tuple(CAPTION_OUTPUTS)).pack(fill='x')
    ttk.Label(captions, text='Enter one line per cue: start seconds | end seconds | caption',
              wraplength=295, justify='left').pack(anchor='w', pady=(4, 0))
    timeline = text_widget(captions, 4, editable=True)
    controls = ttk.Frame(captions)
    controls.pack(fill='x')
    preview = text_widget(captions, 6)
    reviewed = None
    pending = False

    def current_plan():
        return caption_plan(title.get(), target.get(), timeline.get('1.0', 'end-1c'))

    def review():
        nonlocal reviewed
        reviewed = None
        export_button.configure(state='disabled')
        try:
            reviewed, description = current_plan()
        except (ValueError, ValidationFailed):
            write(preview, 'Enter a title and valid caption rows before reviewing.', clear=True)
            return
        write(preview, description, clear=True)
        export_button.configure(state='normal')

    def export():
        nonlocal pending, reviewed
        if pending or reviewed is None or not is_enabled():
            return
        try:
            current, _ = current_plan()
        except (ValueError, ValidationFailed):
            current = None
        if current != reviewed:
            reviewed = None
            export_button.configure(state='disabled')
            write(preview, 'The caption fields changed. Review the updated draft before exporting.', clear=True)
            return
        payload = dict(reviewed)
        if not messagebox.askyesno('Export local caption file',
                                   f"Write {CAPTION_OUTPUTS[payload['target']]} for {payload['title']} "
                                   'to a new JARVIS workspace handoff folder? No editor will open.',
                                   parent=root, default='no') or not is_enabled():
            return
        pending = True
        reviewed = None
        export_button.configure(state='disabled')

        def completed(data):
            nonlocal pending
            pending = False
            path = data.get('path')
            write(preview, f'Handoff created:\n{path}' if path else 'Backend did not return an output path.',
                  clear=True)

        def failed(error):
            nonlocal pending
            pending = False
            write(preview, str(error), clear=True)

        request(lambda: client.call('/api/workbench/media', payload), completed, failed)

    ttk.Button(controls, text='Review draft', command=review).pack(side='left', padx=(0, 5))
    export_button = ttk.Button(controls, text='Export local file', command=export, state='disabled')
    export_button.pack(side='left')

    def refresh(_event=None):
        selected = tabs.select()
        if selected == str(overview):
            refresh_overview()
        elif selected == str(projects):
            refresh_projects()

    tabs.bind('<<NotebookTabChanged>>', refresh)
    return refresh
