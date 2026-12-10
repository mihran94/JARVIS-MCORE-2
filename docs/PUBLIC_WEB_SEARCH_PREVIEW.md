# Public web search from the JARVIS HUD

In the JARVIS conversation, type `/search <public query>`. JARVIS builds the
DuckDuckGo search URL locally and shows the destination and the exact query.
Submitting the preview never opens a browser, sends attachments, creates a
task, or calls an AI provider. The same applies in Gemini Chat mode.

Select **Open browser search** only after reviewing the query. This gives
the normal browser a new page without giving it a reference back to the
HUD. Treat the query as public: this click sends it to DuckDuckGo. The HUD
does not fetch or summarize results and never reports that it found any.
If the platform blocks new windows, nothing is sent from a fallback.

An Emergency Stop or disconnect clears previews; it does not undo a search
the owner already opened in their browser. This feature does not touch
authenticated browser sessions, request API keys, or change the isolated
browser automation adapter. Opening a live Windows browser remains a manual
acceptance check.

## Optional isolated navigation draft

**Review isolated browser task** carries the same query into Workspace →
Browser. The owner chooses an installed isolated adapter and continues only
with an active session that explicitly includes that adapter's app, Pointer,
and the fixed DuckDuckGo origin. **Prepare navigation task** creates a single
pinned browser-navigation action for an isolated blank context. It does not
run that action, start a new permission session, substitute another browser,
or read from the signed-in profile. The existing broker checks target and
destination at execution. If there is no unique blank target, the adapter
refuses rather than switching an unrelated tab.

It still does not retrieve search results or verify web research.

After an exact successful DuckDuckGo navigation, **Prepare read of search
page** in Tasks can stage one separate, scoped DOM text observation.
The server requires same-task passing navigation evidence and confirms that
the requested and observed URLs match the fixed search origin. The owner
still reviews and runs it separately. The existing browser tool exposes
only its bounded visible-text excerpt as data in Task detail. This is not
ranked search results, a crawler, a quote-verification engine, or a claim
that the page's text is true.
