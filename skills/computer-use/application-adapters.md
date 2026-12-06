# Application adapters

An adapter declares what one application can be asked to do. It is a list of reusable
workflows, never a list of screen coordinates, and every workflow names the control
tool it drives, so it is audited, approved and verified like any other action.

The registry lives in src/jarvis/control/applications.py. The declared applications
are Windows File Explorer, Command Prompt, Google Chrome, Microsoft Edge, Mozilla
Firefox, Microsoft Word, Microsoft Excel, Microsoft Outlook, Visual Studio Code,
CapCut, Adobe Photoshop, Adobe After Effects, DaVinci Resolve and Windows Notepad.

## The honest status

Every adapter starts at not tested. An adapter may only claim supported when the
exercise ledger holds a **live** exercise for that application, and the compatibility
register is the only place that says so. A simulated exercise proves the plumbing and
never the application.

At the time of writing, no application has been exercised on the owner desktop, so
every adapter is not tested, and the browser engines are the only ones with an
automated fixture behind them.

## What the workflows share

* Every workflow is a typed action with a declared category requirement. A session
  that does not cover the category does not grant it.
* A workflow that needs an exact approval says so. Opening an application, running a
  command, downloading, saving a file, submitting a form and rendering are all in
  that group.
* A workflow never hardcodes a coordinate. It targets an element by name, control type
  or automation id, and falls back to a coordinate only when the element is not
  available and the owner has seen that decision.

## The applications that are deliberately limited

* Outlook declares a draft and nothing else. Sending is a separate decision with its
  own approval of the recipient and the content.
* Photoshop, After Effects and DaVinci Resolve declare opening, importing and
  rendering. No plugin, script, macro or batch action is driven.
* Excel declares opening and reading. No formula is evaluated and no external link
  is followed.
