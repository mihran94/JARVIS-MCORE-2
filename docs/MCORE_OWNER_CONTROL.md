# JARVIS M-CORE owner control

These commands all target the existing M-CORE installation. They don't
start a second JARVIS, connect an account, enable SSH, or open a port.

## Terminal (Windows CMD)

From the JARVIS app folder:

```bat
run_jarvis.cmd --root "%CD%\preview-data" control status
run_jarvis.cmd --root "%CD%\preview-data" control coding-preview --coding-provider openai < request.txt
```

Use the same data root used when launching the desktop. Save `request.txt`
as UTF-8. Choose your actual coding provider. The preview prints the proposed
destination and cleaned text only. It never calls the provider or creates an
approval token. Review the text and use `/agent coding <request>` in the
desktop main chat to enter the normal owner-approved workflow. The existing
local `stop` command remains the Emergency Stop; it is not exposed by the bot.

## Owner SSH session

If you **already have** an authenticated SSH session to your own Windows
computer, use the same commands from that session, in the same app directory
and with the same data root. No JARVIS SSH service or remote listener exists.
Do not expose an unrestricted shell as a bot or add this to a public listener.

## Bot adapter

An owner-run, already authenticated adapter can call this local executable:
`run_jarvis.cmd --root "<fixed data directory>" control bot`. Send exactly one
UTF-8 JSON object on stdin, then close stdin. Supported requests are
`{"command":"help"}` and `{"command":"status"}`. Only task IDs, recorded
states and the Emergency Stop flag are returned, never titles or paths.
This is a local integration interface, not a connected Telegram/Discord bot.
The adapter must use a fixed invocation under the owner's access policy, not accept
an executable, shell fragment, directory or path from a chat message.
There is no bot command to approve, run, stop, send a prompt or modify the PC.
