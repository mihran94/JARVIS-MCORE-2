# The API

Every operation is a method of the Computer Use engine. The engine is created over the
control runtime and the orchestrator:

    from jarvis.control.sdk import ComputerUseEngine

    engine = ComputerUseEngine(app.control, adapter_id='windows',
                               orchestrator=app.orchestrator)

## Observations

| Operation | Returns | Notes |
|---|---|---|
| list_windows | every visible window with its identity and focus | read-only |
| get_active_window | the focused window, or None | read-only |
| inspect_window | a fresh observation of one window | needs a session |
| capture_window | the local path, the digest and the method used | needs a session; the image never leaves the machine |
| get_ui_tree | the accessibility tree of one window | needs a session; bounded in depth and in nodes |
| find_element | one element, or None | needs a session; exact, case-insensitive match |
| wait_for_element | one element, or None when the wait runs out | needs a session |
| verify_result | the checks and whether they matched | needs a session; reads the window back |

## Actions

| Operation | Tool | Notes |
|---|---|---|
| click | control.click | needs the pointer category in scope |
| double_click | control.double_click | needs the pointer category in scope |
| type_text | control.type_text | needs the keyboard and text categories |
| press_keys | control.hotkey | needs the keyboard category |
| scroll | control.scroll | needs the pointer category |
| drag | control.drag | needs the pointer category |
| focus_window | control.window | needs the window category |
| launch_app | control.app_open | always an exact approval |
| stop_execution | the emergency stop | releases held input and ends the session |

An action returns one of:

* status succeeded or failed, with the recorded output and the error code;
* status awaiting_approval, with the task id, when the action needs an exact
  approval that the owner has not given yet.

An action is never retried by the SDK. The task in the HUD is the single place a
second attempt is decided.

## The lifecycle hooks

A hook observes; it never decides. The engine calls it and continues, so a broken
hook cannot turn a refusal into a success.

    engine.hooks = LifecycleHooks(
        on_initialize=..., on_observe=...,
        on_pre_action=..., on_post_action=...,
        on_recovery=..., on_cancel=...,
    )
