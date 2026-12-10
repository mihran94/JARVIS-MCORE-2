"""Native, local-only provider settings for the owner-controlled JARVIS API."""
from __future__ import annotations

import math
from decimal import Decimal
from urllib.parse import quote

PROVIDERS_PATH = '/api/providers'
LABELS = {'gemini_live': 'Gemini Live (primary)', 'minimax': 'MiniMax',
          'openai': 'OpenAI', 'groq': 'Groq', 'nvidia': 'NVIDIA NIM (preview only)',
          'local': 'Local voice'}
FREE_TIER_STATUS = {
    'gemini_key_missing': 'Save a Gemini key first.',
    'gemini_disabled': 'Enable Gemini Live in this panel.',
    'gemini_free_tier_unconfirmed': 'This key does not have a matched Free Tier record.',
}


def masked_provider(row):
    """Never expose or retain unexpected credential or error fields."""
    if not isinstance(row, dict):
        return None
    provider = row.get('provider_id')
    if not isinstance(provider, str) or provider not in LABELS:
        return None
    raw_cap = row.get('spending_cap')
    cap = float(raw_cap) if type(raw_cap) in {int, float} and 0 <= raw_cap <= 1000 else None
    return {
        'id': provider, 'name': LABELS[provider], 'credential_saved': row.get('credential') == 'present',
        'enabled': row.get('owner_enabled') is True, 'transport': row.get('transport_available') is True,
        'cap': cap, 'free_verified': row.get('free_tier_verified') is True
        and row.get('gemini_readiness') == 'local_record_matched',
        'free_status': FREE_TIER_STATUS.get(row.get('gemini_readiness'), 'Free Tier is not confirmed.')
        if isinstance(row.get('gemini_readiness'), str) else 'Free Tier is not confirmed.',
    }


def provider_cap(raw):
    """Accept an explicit number matching the backend limit, not a blank draft."""
    text = raw.strip()
    if not text or len(text) > 16 or not all(char in '0123456789.' for char in text):
        raise ValueError('Enter an amount from 0 to 1000.')
    try:
        cap = Decimal(text)
    except ArithmeticError as exc:
        raise ValueError('Enter an amount from 0 to 1000.') from exc
    amount = float(cap)
    if not math.isfinite(amount) or not 0 <= amount <= 1000:
        raise ValueError('Enter an amount from 0 to 1000.')
    return amount


def provider_change(client, provider, field, value):
    """Write exactly one owner-requested field to one known local endpoint."""
    if provider not in LABELS or provider == 'local':
        raise ValueError('Provider cannot be changed here.')
    if field == 'credential':
        if not isinstance(value, str) or not value.strip() or len(value) > 4096:
            raise ValueError('Enter a non-empty key of up to 4096 characters.')
    elif field == 'clear_credential':
        if value is not True:
            raise ValueError('Key removal requires confirmation.')
    elif field == 'owner_enabled':
        if provider == 'nvidia' or type(value) is not bool:
            raise ValueError('Provider activation is not available.')
    elif field == 'spending_cap':
        if provider == 'nvidia' or type(value) not in {float, int} or not 0 <= value <= 1000:
            raise ValueError('Spending cap is not available.')
    else:
        raise ValueError('Unknown provider change.')
    response = client.call(PROVIDERS_PATH + '/' + quote(provider, safe=''), {field: value})
    row = masked_provider(response.get('provider') if isinstance(response, dict) else None)
    if row is None or row['id'] != provider:
        raise ValueError('Unexpected provider response.')
    # An acknowledgement must show the exact expected masked outcome.
    verified = {
        'credential': lambda: row['credential_saved'],
        'clear_credential': lambda: not row['credential_saved'],
        'owner_enabled': lambda: row['enabled'] is value,
        'spending_cap': lambda: row['cap'] == value,
    }
    if not verified[field]():
        raise ValueError('The provider change was not confirmed.')
    return row


def attach_provider_settings(parent, root, client, request, write, is_enabled, *, colours=None):
    """Mount provider controls, returning a callback to load masked local status.

    All network I/O is through the existing authenticated loopback client. In
    particular the UI does not probe a vendor, change a cap on refresh, set an
    account's billing tier, or write a Free Tier attestation.
    """
    import tkinter as tk
    from tkinter import messagebox, ttk

    # Kept for the shared native panel interface. Secrets never enter the chat log.
    del write
    rows = {}
    loading = False
    busy = False
    chosen = tk.StringVar()
    label = tk.StringVar(value='Loading local provider settings…')
    cap = tk.StringVar()
    notice = tk.StringVar(value='Settings does not contact an AI provider.')

    header = {'foreground': colours['PRI']} if colours and 'PRI' in colours else {}
    ttk.Label(parent, text='Provider settings', font=('Segoe UI', 13, 'bold'),
              **header).pack(anchor='w')
    controls = ttk.Frame(parent)
    controls.pack(fill='x', pady=(7, 5))
    controls.columnconfigure(0, weight=1)
    selector = ttk.Combobox(controls, textvariable=chosen, state='disabled')
    selector.grid(row=0, column=0, sticky='ew', padx=(0, 4))
    ttk.Label(parent, textvariable=label, justify='left', wraplength=295).pack(anchor='w', pady=(4, 8))
    key_line = ttk.Frame(parent)
    key_line.pack(fill='x', pady=(0, 5))
    key_line.columnconfigure(0, weight=1)
    ttk.Label(key_line, text='API key (write-only)').grid(row=0, column=0, sticky='w')
    key_box = ttk.Entry(key_line, show='*', exportselection=False)
    key_box.grid(row=1, column=0, sticky='ew', padx=(0, 4))
    key_buttons = ttk.Frame(parent)
    key_buttons.pack(fill='x', pady=(0, 6))
    cap_line = ttk.Frame(parent)
    cap_line.pack(fill='x', pady=(0, 5))
    ttk.Label(cap_line, text='Spending cap').pack(side='left', padx=(0, 5))
    cap_box = ttk.Entry(cap_line, textvariable=cap, width=9)
    cap_box.pack(side='left', padx=(0, 5))
    ttk.Label(parent, textvariable=notice, justify='left', wraplength=295).pack(anchor='w', pady=(5, 0))

    def current():
        return rows.get(chosen.get())

    def clear_key():
        was_disabled = key_box.instate(('disabled',))
        if was_disabled:
            key_box.configure(state='normal')
        key_box.delete(0, 'end')
        if was_disabled:
            key_box.configure(state='disabled')

    def enable_states():
        row = current()
        editable = bool(row and row['id'] != 'local' and is_enabled() and not busy and not loading)
        advanced = editable and row['id'] != 'nvidia'
        selector.configure(state='readonly' if rows and not (loading or busy) else 'disabled')
        refresh_button.configure(state='disabled' if loading or busy else 'normal')
        key_box.configure(state='normal' if editable else 'disabled')
        save_key_button.configure(state='normal' if editable else 'disabled',
                                  text='Replace key' if row and row['credential_saved'] else 'Save key')
        remove_button.configure(state='normal' if editable and row['credential_saved'] else 'disabled')
        toggle_button.configure(state='normal' if advanced else 'disabled',
                                text='Disable' if row and row['enabled'] else 'Enable')
        cap_box.configure(state='normal' if advanced and row['cap'] is not None else 'disabled')
        cap_save.configure(state='normal' if advanced and row['cap'] is not None else 'disabled')

    def show_row():
        row = current()
        if row:
            key_status = 'Key saved locally.' if row['credential_saved'] else 'No key saved.'
            switch = 'Enabled.' if row['enabled'] else 'Disabled.'
            price = '' if row['cap'] is None else f' Current cap: {row["cap"]:g}.'
            if row['id'] == 'gemini_live':
                free = ('Free Tier record matches this key.' if row['free_verified'] else row['free_status'])
                text = f'{switch} {key_status} {free}{price}'
            elif row['id'] == 'nvidia':
                text = f'{key_status} NVIDIA remains preview-only. Paid calls are blocked.'
            elif row['id'] == 'local':
                text = 'Runs locally. There is no API key or billing control here.'
            else:
                transport = 'Transport available.' if row['transport'] else 'No transport available.'
                text = f'{switch} {key_status} {transport}{price}'
                if row['cap'] == 0:
                    text += ' Paid requests are blocked.'
            label.set(text)
            cap.set('' if row['cap'] is None else f'{row["cap"]:g}')
        else:
            label.set('No provider settings available.')
            cap.set('')
        enable_states()

    def failure(_message):
        nonlocal busy, loading
        busy = loading = False
        # The request may have been accepted before the response was lost.
        # Avoid applying another change to an unknown provider state.
        rows.clear()
        selector.configure(values=())
        chosen.set('')
        clear_key()
        show_row()
        notice.set('Could not confirm provider settings. Check locally before trying again.')

    def display_report(report):
        nonlocal loading
        if not isinstance(report, dict) or not isinstance(report.get('providers'), list):
            failure(None)
            return
        selected = chosen.get()
        rows.clear()
        masked = [masked_provider(raw) for raw in report['providers']]
        by_id = {row['id']: row for row in masked if row is not None}
        rows.update({LABELS[key]: by_id[key] for key in LABELS if key in by_id})
        selector.configure(values=list(rows))
        chosen.set(selected if selected in rows else next(iter(rows), ''))
        loading = False
        show_row()
        notice.set('Local settings checked. No provider request was made.')

    def refresh():
        nonlocal loading
        if loading or busy:
            return
        clear_key()
        loading = True
        enable_states()
        request(lambda: client.call(PROVIDERS_PATH), display_report, failure)

    def perform(field, value):
        nonlocal busy
        row = current()
        if row is None or busy or loading or not is_enabled():
            return
        provider = row['id']
        busy = True
        enable_states()
        notice.set('Saving owner change locally…')

        def saved(updated):
            nonlocal busy
            busy = False
            rows[updated['name']] = updated
            show_row()
            notice.set('Saved locally. No provider request was made.')

        request(lambda: provider_change(client, provider, field, value), saved, failure)

    def save_key():
        row = current()
        if not row or save_key_button.instate(('disabled',)) or not is_enabled():
            return
        value = key_box.get().strip()
        if not value or len(value) > 4096:
            notice.set('Enter a non-empty key of up to 4096 characters.')
            return
        if row['credential_saved'] and not messagebox.askyesno(
            'Replace API key', f"Replace the saved key for {row['name']} on this PC?",
            parent=root, default='no',
        ):
            clear_key()
            return
        clear_key()
        perform('credential', value)

    def remove_key():
        row = current()
        if row and not remove_button.instate(('disabled',)) and messagebox.askyesno(
            'Remove API key', f"Remove the saved key for {row['name']} from this PC?",
            parent=root, default='no',
        ):
            clear_key()
            perform('clear_credential', True)

    def toggle_provider():
        row = current()
        if not row or toggle_button.instate(('disabled',)):
            return
        enable = not row['enabled']
        title = 'Enable provider' if enable else 'Disable provider'
        extra = (' This does not send anything now. Future approved requests may incur charges.'
                 if enable else ' Future requests will be blocked.')
        if messagebox.askyesno(title, f"{title.split()[0]} {row['name']}?{extra}",
                               parent=root, default='no'):
            clear_key()
            perform('owner_enabled', enable)

    def change_cap():
        row = current()
        if not row or cap_save.instate(('disabled',)):
            return
        try:
            value = provider_cap(cap.get())
        except ValueError as exc:
            notice.set(str(exc))
            return
        if value == row['cap']:
            notice.set('The spending cap is unchanged.')
            return
        message = (f"Set the cap for {row['name']} to {value:g}? "
                   + ('This can permit charges on later approved requests.' if value else
                      'A zero cap blocks paid requests.'))
        if messagebox.askyesno('Change spending cap', message, parent=root, default='no'):
            clear_key()
            perform('spending_cap', value)

    refresh_button = ttk.Button(controls, text='Check locally', command=refresh)
    refresh_button.grid(row=0, column=1)
    save_key_button = ttk.Button(key_line, text='Save key', command=save_key, state='disabled')
    save_key_button.grid(row=1, column=1)
    remove_button = ttk.Button(key_buttons, text='Remove key', command=remove_key, state='disabled')
    remove_button.pack(side='left', padx=(0, 4))
    toggle_button = ttk.Button(key_buttons, text='Enable', command=toggle_provider, state='disabled')
    toggle_button.pack(side='left')
    cap_save = ttk.Button(cap_line, text='Save cap', command=change_cap, state='disabled')
    cap_save.pack(side='left')
    key_box.configure(state='disabled')
    cap_box.configure(state='disabled')

    def switch_selection(_event):
        clear_key()
        show_row()

    selector.bind('<<ComboboxSelected>>', switch_selection)
    parent.bind('<Unmap>', lambda _event: clear_key(), add='+')
    # Never export this write-only entry through normal copy/cut gestures.
    for event in ('<<Copy>>', '<<Cut>>', '<Control-c>', '<Control-x>', '<Control-Insert>', '<Shift-Delete>'):
        key_box.bind(event, lambda _event: 'break')
    return refresh
