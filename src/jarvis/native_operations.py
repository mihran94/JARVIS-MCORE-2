"""Native mission tracking and bounded companion review."""
from time import time
from urllib.parse import quote


def mission_payload(goal, checkpoints):
    goal = goal.strip()
    steps = [line.strip() for line in checkpoints.splitlines() if line.strip()]
    if not 1 <= len(goal) <= 2000 or len(steps) > 64 or any(len(step) > 500 for step in steps):
        raise ValueError('Enter a goal and up to 64 checkpoints, one per line.')
    return {'goal': goal, 'checkpoints': steps}


def describe_companion(data):
    lines = []
    for key, title in (('devices', 'Known devices'), ('requests', 'Pending pairing requests')):
        lines.append(title)
        rows = data.get(key, [])
        if not rows:
            lines.append('None')
        for row in rows:
            label = str(row.get('label', 'Unnamed'))[:100]
            if key == 'devices':
                state = 'Active' if row.get('active') else 'Inactive'
                label += ' | ' + state
                if row.get('scopes'):
                    label += ' | ' + ', '.join(map(str, row['scopes']))
            lines.append(label)
        lines.append('')
    return '\n'.join(lines)


def attach_operations(notebook, root, client, request, write, is_enabled, *, colours=None):
    """Attach the Python owner interface without widening network access."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    text_style = {'bg': colours['PANEL2'], 'fg': colours['WHITE']} if colours else {}
    missions = ttk.Frame(notebook, padding=10)
    companion = ttk.Frame(notebook, padding=10)
    notebook.add(missions, text='Missions')
    notebook.add(companion, text='Phone')
    ttk.Label(missions, text='Mission tracking', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    tree = ttk.Treeview(missions, columns=('state',), show='tree headings', selectmode='browse', height=5)
    tree.heading('#0', text='Goal')
    tree.heading('state', text='State')
    tree.column('#0', width=165, minwidth=60)
    tree.column('state', width=85, minwidth=60, stretch=False)
    tree.pack(fill='both', expand=True, pady=6)
    detail = tk.Text(missions, height=8, width=28, wrap='word', state='disabled', **text_style)
    detail.pack(fill='both', expand=True)
    bar = ttk.Frame(missions)
    bar.pack(fill='x', pady=(5, 0))

    def error(value):
        write(detail, str(value), clear=True)

    def update_list(payload):
        if notebook.select() != str(missions):
            return
        selected = tree.selection()
        for item in tree.get_children():
            tree.delete(item)
        for row in payload.get('missions', [])[:75]:
            key = row.get('mission_id')
            if isinstance(key, str) and key:
                tree.insert('', 'end', iid=key, text=str(row.get('goal') or 'Mission'),
                            values=(str(row.get('status') or 'Unknown'),))
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])
        else:
            write(detail, 'Select a mission to see its checkpoints.', clear=True)

    def refresh_missions():
        request(lambda: client.call('/api/missions'), update_list, error)

    def inspect(_event=None):
        selection = tree.selection()
        if not selection:
            return
        key = selection[0]
        def display(result):
            if tree.selection() != (key,):
                return
            lines = [result.get('goal', ''), 'Status: ' + str(result.get('status') or 'Unknown')]
            lines.extend(str(c.get('title', 'Checkpoint')) + ' | ' + str(c.get('status') or 'Unknown')
                         for c in result.get('checkpoints', []))
            write(detail, '\n'.join(lines), clear=True)
        request(lambda: client.call('/api/missions/' + quote(key, safe='')), display, error)

    def new_mission():
        if not is_enabled():
            return
        dlg = tk.Toplevel(root)
        dlg.title('Track a mission locally')
        dlg.transient(root)
        ttk.Label(dlg, text='Goal').pack(anchor='w', padx=12, pady=(8, 0))
        goal = ttk.Entry(dlg, width=48)
        goal.pack(fill='x', padx=12, pady=4)
        ttk.Label(dlg, text='Checkpoints, one per line. This does not start execution.').pack(anchor='w', padx=12)
        steps = tk.Text(dlg, height=5, width=48, **text_style)
        steps.pack(fill='both', expand=True, padx=12, pady=4)
        def save():
            if not is_enabled():
                return
            try:
                payload = mission_payload(goal.get(), steps.get('1.0', 'end-1c'))
            except ValueError as exc:
                messagebox.showwarning('Check the mission', str(exc), parent=dlg)
                return
            btn.configure(state='disabled')
            def done(_value):
                if dlg.winfo_exists():
                    dlg.destroy()
                refresh_missions()
            def failed(reason):
                if dlg.winfo_exists():
                    btn.configure(state='normal')
                    messagebox.showwarning('Mission not saved', reason, parent=dlg)
            request(lambda: client.call('/api/missions', payload), done, failed)
        btn = ttk.Button(dlg, text='Save tracking mission', command=save)
        btn.pack(anchor='w', padx=12, pady=8)
        goal.focus_set()
    ttk.Button(bar, text='New tracking mission', command=new_mission).pack(side='left')
    ttk.Button(bar, text='Refresh', command=refresh_missions).pack(side='left', padx=6)
    tree.bind('<<TreeviewSelect>>', inspect)

    ttk.Label(companion, text='Phone companion status', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(companion, text='Shows requests and known devices. Does not expose the PC over the network.',
              wraplength=300, justify='left').pack(anchor='w', pady=4)
    phone_text = tk.Text(companion, height=15, width=28, wrap='word', state='disabled', **text_style)
    phone_text.pack(fill='both', expand=True)
    def refresh_phone():
        def render(data):
            if notebook.select() == str(companion):
                write(phone_text, describe_companion(data), clear=True)
        request(lambda: client.call('/api/mobile/pairing-review'), render,
                lambda value: write(phone_text, value, clear=True))
    ttk.Button(companion, text='Refresh local status', command=refresh_phone).pack(anchor='w', pady=6)
    return {str(missions): refresh_missions, str(companion): refresh_phone}
