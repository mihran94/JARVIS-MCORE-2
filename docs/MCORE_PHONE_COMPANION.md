# JARVIS M-CORE Phone Companion

The built-in `/mobile/dashboard` page is a **read-only task-status dashboard**, not a
second JARVIS app. Start the existing Windows desktop build from CMD. For local
development, open the dashboard on the same loopback origin as the running HUD.

1. Open the dashboard and request read-only access.
2. In the desktop app, open **Settings → Workspace → Phone** (or type `/agent phone`).
   Select **Refresh phone requests**, compare the full ID, and approve only the
   matching request.
3. Enter the single-use desktop code in the dashboard and select **Refresh tasks**.
   The dashboard displays task IDs and states, not prompts, files, or model output.
4. **Clear this session**, leaving the page, or expiration clears the credential
   from the page. A different browser or new page requires fresh pairing.
   Clearing the page is not server-side revocation.

The page makes no requests on load. The credential stays in page memory, requests
omit owner cookies, and network operations stay on the same origin. There are no
phone actions for starting jobs, approving tasks, or controlling the PC.

The standard desktop server still listens on loopback. A physical phone cannot
reach the PC's loopback address. No LAN listener, tunnel, certificate, remote
hosting, QR link, push notifications, or background access is introduced by this
change. Do not expose the desktop server to the network for this dashboard.
