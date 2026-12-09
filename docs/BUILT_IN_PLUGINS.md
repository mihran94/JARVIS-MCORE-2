# Built-in plugins

Open **Settings → Plugins** in the JARVIS desktop window. The list comes from the
local owner-authenticated API. It does not install code, import external packages,
or send data to a provider.

**Computer Use** opens the existing workspace panel. Enabling the plugin does
not start a session, grant permissions, or approve any action. Start a scoped
session and review any required approval before dispatch. Notepad save requires
its exact approval and independently verifies the saved bytes.

Disabling Computer Use ends the control session, releases held input and cancels
pending control work without stopping voice or unrelated tasks. It does not undo
work already underway; inspect uncertain results before retrying. Re-enabling
does not restore the old session or cancelled tasks. Emergency Stop remains a
separate core control.

The setting is stored locally. Existing installations retain their previous
availability until the owner sets it. An unreadable or malformed saved setting
disables Computer Use rather than authorizing it. CapCut Editing is a separate
future plugin, not installed or tested here.
