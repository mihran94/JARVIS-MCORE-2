# The trusted MCP host: the owner's guide

An MCP server is a program the assistant may call. Because it is a program, it is
untrusted by default: it may only be used when the owner has put it on an explicit
allow-list **and** switched it on, and every call it receives is decided first.

This document is the owner-facing half of that: how a server is accepted, how it is
called, what the host refuses, and what is still missing.

## The commands

All of them live under the same data root as the rest of the installation
(`--root`, by default the per-user application data directory).

| Command | What it does |
|---|---|
| `jarvis mcp list` | The allow-listed servers, whether each is enabled, and the tools each one offers. A disabled server is never started, so its tools stay unknown. |
| `jarvis mcp add <server_id> --command <path> [--arg <value>]...` | Allows a server. It is stored **disabled**. The command must be an absolute path to an existing executable file; a relative path, a directory and a missing file are all refused. |
| `jarvis mcp add ... --risk R0|R1|R2|R3` | The risk the owner declares for the server's tools. The default is `R1`. `R3` is always refused, whatever the approval. |
| `jarvis mcp enable <server_id>` | The owner's switch. A server that was never allowed cannot be enabled. |
| `jarvis mcp disable <server_id>` | The switch, the other way. A disabled server is never started and never called. |
| `jarvis mcp remove <server_id>` | Takes the server off the allow-list. It can never run again. |
| `jarvis mcp call <server_id> <tool_name> [--arg key=value]...` | Calls one tool of one enabled server through the ordinary path. |
| `jarvis mcp call ... --approve <action_hash>` | Runs a call that is waiting for the owner's approval. The hash is the one the refused call printed. |

Example, with the test server that ships with the repository:

```
jarvis mcp add demo --command /usr/bin/python3 --arg /path/to/mcp_stdio_server.py --risk R1
jarvis mcp enable demo
jarvis mcp list
jarvis mcp call demo echo --arg text=hello
```

A consequential call (R1 or R2) does not run on the first try. The first call is
refused with the exact action hash and nothing reaches the server; the owner repeats
the same call with that hash:

```
jarvis mcp call demo echo --arg text=hello
# -> outcome: approval_required, action_hash: 46cecc1c...
jarvis mcp call demo echo --arg text=hello --approve 46cecc1c...
# -> outcome: succeeded, decision.reason: mcp_owner_approved
```

The approval is bound to that exact action and its exact arguments, and it is consumed
once. Replaying the same hash does not run the call a second time.

## Where the state lives

The owner's list is one file: `<data root>/mcp_servers.json`, beside
`credentials.json`. It is replaced atomically and written with owner-only
permissions (0600), the same way the credential file is.

The file holds a command, a fixed argument vector, a risk and a switch. It holds no
credential: an argument whose name looks like a credential (`--api_key`, `token=...`)
is refused at `mcp add` time, so a secret cannot reach a command line or this file.

The file is the only source of truth. It is read again on every start, so a server
that was allowed and enabled is still allowed and enabled after a restart.

## The security rules

These hold for every call, and they are enforced in the host, not in the caller's
good intentions:

1. **Allow-list.** A server that is not on the list can never be called. Enabling an
   unknown server is refused.
2. **Owner enablement.** An allow-listed server starts disabled and is never started
   until the owner enables it.
3. **No shell.** The command and its arguments are a fixed argv. There is no
   interpolation, no shell and no model-supplied argument.
4. **A reduced environment.** The server inherits a minimal environment: `PATH`,
   `HOME`, `PYTHONUNBUFFERED`, `PYTHONIOENCODING` and the temporary directory. It
   never inherits the owner's tokens.
5. **No network from the host.** The transport is stdio. A server that declares that it
   wants network access is refused by the host (`mcp_network_server_refused`).
6. **Bounded transport.** One timeout bounds the handshake and every read, one limit
   bounds the size of a single message, and the server's standard error is discarded so
   it cannot flood the terminal.
7. **Schema validation.** A published schema is validated before the tool is
   registered, and every argument is validated against it. Unknown arguments are
   refused even when the schema would allow them.
8. **No credential forwarding.** An argument whose name looks like a credential is
   refused before it can be stored in a record or sent to a server.
9. **A description is data, never an instruction.** A tool whose description tries to
   instruct the assistant is refused at registration and is never callable.
10. **R3 is denied.** A restricted tool is refused by the policy engine and by the MCP
    host, with or without an approval.
11. **The ordinary path.** A call becomes a typed action: the policy gateway decides
    it, a consequential call waits for an exact single-use owner approval, the broker
    dispatches it, and the audit trail records every step.
12. **A decision object per call.** Every call that reaches the gateway - allowed
    or refused - produces a decision object in `mcp_call_decisions` and an
    `mcp.tool_call` audit event. A call that never reaches the gateway (an unknown
    server, a credential-shaped argument) is refused before anything is written.

## What the call path looks like

```
jarvis mcp call demo echo --arg text=hello
  -> the owner's list is read and the registry rebuilt
  -> the server is started (stdio), its tools are listed and their schemas validated
  -> the call becomes a typed action (task + action in the ordinary tables)
  -> the policy engine decides it (R0 allow, R1/R2 need an approval, R3 denied)
  -> the approval service consumes one exact, unused owner approval
  -> the broker dispatches the action, which asks the MCP gateway
  -> the gateway decides again: schema, credential arguments, hostile description, risk
  -> the decision object is stored and the audit trail is written
```

The host decides what the call *is*; the broker decides whether it may *run*. Both
have to agree, and neither can be skipped.

## What is still missing

Honest gaps, in the order they matter:

* **No third-party MCP server has ever been run on the owner machine.** The only
  server this path has been exercised against is the repository's own test fixture
  (`tests/fixtures/mcp_stdio_server.py`), which speaks JSON-RPC over stdio and
  reaches no network. Accepting a real third-party server - and any risk that comes
  with an unvetted program - is an owner decision that has not been taken.
* **The application's own registry is still empty.** `src/jarvis/app.py` builds
  `McpRegistry()` with no servers, so the API and the HUD report no MCP server.
  The owner's list is read by the CLI path in this track; wiring
  `App.open()` to the same file is a one-line change that was outside this track's
  edit scope.
* **A server is started before its risk is known.** The tools of a server are read
  from it, and the per-tool risk is a property of the server, so an R3 server is
  started before the policy refuses the call. The call itself never reaches the
  server.
* **No version pinning beyond the recorded entry.** The owner's list records the
  command and the arguments; it does not pin a signed version or a checksum of the
  program, so a replaced file at the same path would be run.
* **No Windows run.** The commands and the transport were exercised on Linux in this
  repository; the owner acceptance on Windows is not done.
* **The owner's approval is a command-line hash.** It is exact and single use, but it
  is presented by the owner on the command line rather than through an authenticated
  channel.

## Where the code is

| File | What it holds |
|---|---|
| `src/jarvis/mcp/owner.py` | The owner's list: the store, the allow-list rules, the switches, the masked view. |
| `src/jarvis/mcp/call.py` | The typed bridge and the brokered call: the argument model, the typed tool, the approval binding. |
| `src/jarvis/mcp/gateway.py` | The MCP decision point: schema, credential arguments, hostile descriptions, risk, the decision object. |
| `src/jarvis/mcp/client.py` | The stdio transport: fixed argv, reduced environment, bounded reads. |
| `src/jarvis/__main__.py` | The `jarvis mcp` commands. |
| `tests/fixtures/mcp_stdio_server.py` | A real MCP server over stdio, used by the integration tests. |
| `tests/integration/test_mcp_owner_cli.py` | The owner path end to end, including the refusals. |
