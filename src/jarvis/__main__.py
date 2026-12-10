"""Command line interface.

The CLI is the local owner's direct channel: it runs as the OS user and does not need an
HTTP session. It is not a network security boundary. Every state change it performs goes
through the same policy engine, approval service and tool broker as the API.
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .app import App
from .config import Config
from .core.errors import JarvisError, Refused
from .core.paths import default_root
from .diagnostics import doctor as doctor_module
from .providers.local_workflows import LOCAL_WORKFLOWS

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_UNCERTAIN = 2


def _emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=True, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='jarvis',
        description='JARVIS M-CORE 2.0 - Native desktop with local workflows and explicit model selection.',
    )
    parser.add_argument('--version', action='version', version=f'jarvis-mcore-2 {__version__}')
    parser.add_argument('--root', type=Path, default=default_root(), help='Private owner-controlled data directory')
    parser.add_argument('--provider', default=None, help='Desktop defaults to local-workflows; explicitly choose ollama-local for an installed model.')
    parser.add_argument('--local-model', default=None, help='Exact already installed Ollama model; no download')
    parser.add_argument(
        '--profile',
        default=None,
        choices=['auto', 'lite', 'hybrid', 'ultra'],
        help='Hardware profile; auto measures this machine and selects conservatively',
    )
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('doctor', help='Non-destructive preflight; writes nothing')
    sub.add_parser('setup', help='Guided setup: what is ready, what is missing, what to run next')
    p = sub.add_parser('desktop', help='Open the M-CORE HUD in a native Windows desktop window')
    p.add_argument('--port', type=int, default=0, help='Owned loopback port (0 selects a free port)')
    p.add_argument('--native-preview', action='store_true', help='Use native controls without loading WebView')

    p = sub.add_parser('credential', help='Show or set a provider credential; the value is never echoed')
    p.add_argument('action', choices=['status', 'set', 'clear'])
    p.add_argument('provider', nargs='?', default=None)

    p = sub.add_parser('mcp', help='Owner control of the trusted MCP servers')
    mcp_sub = p.add_subparsers(dest='mcp_command', required=True)
    mcp_sub.add_parser('list', help='The allow-listed servers, their state and their tools')
    p = mcp_sub.add_parser('add', help='Allow a server; it is stored disabled')
    p.add_argument('server_id')
    p.add_argument(
        '--command',
        required=True,
        dest='server_command',
        help='Absolute path to the server executable',
    )
    p.add_argument(
        '--arg',
        action='append',
        default=[],
        dest='server_args',
        help='One fixed argument for the server; may be repeated',
    )
    p.add_argument(
        '--risk',
        default='R1',
        choices=['R0', 'R1', 'R2', 'R3'],
        help='The risk the owner declares for this server; R3 is always refused',
    )
    p.add_argument('--description', default='', help='A short note for the owner')
    for name, summary in (
        ('enable', 'Switch an allow-listed server on'),
        ('disable', 'Switch an allow-listed server off'),
        ('remove', 'Take a server off the allow-list'),
    ):
        p = mcp_sub.add_parser(name, help=summary)
        p.add_argument('server_id')
    p = mcp_sub.add_parser('call', help='Call one tool of an enabled server')
    p.add_argument('server_id')
    p.add_argument('tool_name')
    p.add_argument(
        '--arg',
        action='append',
        default=[],
        dest='tool_args',
        help='A tool argument as key=value; may be repeated',
    )
    p.add_argument(
        '--approve',
        default=None,
        help='The exact action hash of the pending call, as shown by the refused call',
    )
    sub.add_parser('status', help='Provider, stop state, tasks, audit chain')
    from .owner_control import CODING_PROVIDERS

    control = sub.add_parser('control', help='Owner-local status and coding preview; never opens a listener')
    control_sub = control.add_subparsers(dest='control_command', required=True)
    control_sub.add_parser('status', help='Print only task IDs, states and the recorded Emergency Stop state')
    preview = control_sub.add_parser('coding-preview', help='Read a UTF-8 coding request from stdin without sending')
    preview.add_argument('--coding-provider', choices=CODING_PROVIDERS, required=True)
    control_sub.add_parser('bot', help='Read one fixed help/status JSON request from stdin')

    sub.add_parser('capabilities', help='Registered tools, providers and limits')
    p = sub.add_parser(
        'control-exercise',
        help='Exercise the declared application workflows against the simulator and record them in the ledger',
    )
    p.add_argument(
        '--app',
        action='append',
        default=[],
        dest='apps',
        help='Only this application id; may be repeated',
    )
    p = sub.add_parser(
        'capture',
        help='Capture one application window and keep the image in the owner workspace',
    )
    p.add_argument(
        '--app',
        default='',
        dest='capture_app',
        help='The application id to capture; the first window is used when it is empty',
    )
    p.add_argument(
        '--label',
        default='capture',
        dest='capture_label',
        help='What the kept file is called',
    )
    p = sub.add_parser(
        'voice',
        help='The voice agent: the readiness report, and one typed turn',
    )
    voice_sub = p.add_subparsers(dest='voice_command', required=True)
    voice_sub.add_parser('doctor', help='What the voice stack can and cannot do right now')
    wake_once = voice_sub.add_parser('wake-once', help='Explicitly listen once using the installed local speech model')
    wake_once.add_argument('--device', required=True, help='Exact opted-in 16 kHz mono microphone ID')
    wake_once.add_argument('--listen-locally', action='store_true', required=True,
                           help='Consent to one short local microphone capture; never opens a provider session')
    turn = voice_sub.add_parser('turn', help='Run one typed turn and print the spoken answer')
    turn.add_argument('--text', required=True, help='What JARVIS should act on')
    turn.add_argument(
        '--wake',
        default='auto',
        choices=['auto', 'always', 'never'],
        help='How the wake gate is decided for this turn',
    )
    sub.add_parser(
        'evaluate',
        help='Measure the planner against the evaluation set; writes nothing',
    )
    sub.add_parser('recover', help='Startup scan; never re-dispatches an interrupted task')
    sub.add_parser('stop', help='Emergency stop: immediate, no confirmation')
    sub.add_parser('resume', help='Reopen planning after an emergency stop')

    p = sub.add_parser('submit', help='Create and plan a task from a goal')
    p.add_argument('goal')
    p.add_argument('--locale', default='en', choices=['en', 'fr', 'ta', 'tanglish'])
    p.add_argument('--source', default='cli', choices=['text', 'voice', 'api', 'cli'])

    for name in ('show', 'run', 'cancel'):
        p = sub.add_parser(name)
        p.add_argument('task_id')

    p = sub.add_parser('approve', help='Approve one action by its exact action hash')
    p.add_argument('action_id')
    p.add_argument('action_hash')

    p = sub.add_parser('deny', help='Deny one action and cancel its task')
    p.add_argument('action_id')

    p = sub.add_parser('mission-advance', help='Advance an unchanged checkpoint plan; stops for exact approvals')
    p.add_argument('mission_id')
    p.add_argument('--plan-version', type=int, required=True)
    p.add_argument('--checkpoint', required=True)
    for name in ('mission-show', 'mission-recover'):
        p = sub.add_parser(name)
        p.add_argument('mission_id')

    sub.add_parser('handoff-preview', help='Read a task brief from stdin for review; does not execute it')
    p = sub.add_parser('handoff-report', help='Print minimal recorded mission status for owner review')
    p.add_argument('mission_id')

    p = sub.add_parser('dot-preview', help='Prepare a sanitised draft for one owner-supplied private chat')
    p.add_argument('--link', required=True, help='The owner-supplied private Dot chat link')
    p.add_argument('--mission', default=None, help='Mission id whose recorded status is summarised')
    p.add_argument('--goal', default='', help='The owner-authored goal for the draft')

    p = sub.add_parser('dot-open', help='Open the one owner-supplied private chat link in the owner browser')
    p.add_argument('--link', required=True)
    p.add_argument('--dry-run', action='store_true',
                   help='Validate the link and show the destination without opening anything')

    p = sub.add_parser('dot-reply', help='Review an owner-pasted reply; shows a diff and proposes tests')
    p.add_argument('--task', required=True, help='Task id; the reviewed change is prepared under it')
    p.add_argument('--allowed', action='append', default=None, help='A path prefix the patch may touch')
    p.add_argument('--project-root', default=None, help='The repository the reviewed change is prepared against')
    p.add_argument('--dev-root', default=None, help='Where the throwaway worktree is created')

    p = sub.add_parser('dot-run', help='Run the owner-approved tests in the sandbox, exactly once')
    p.add_argument('--task', required=True)
    p.add_argument('--approval', required=True, help='The approval hash bound to the reviewed diff')
    p.add_argument('--run-command', default=None, help='Override the proposed command')
    p.add_argument('--dev-root', default=None, help='Where the reviewed change was prepared')

    p = sub.add_parser('dot-fallback', help='Show the configured provider alternatives the owner may choose from')
    p.add_argument('--current', default='mock')
    p.add_argument('--reason', default='the clarification was not answered')
    p.add_argument('--limit-reported', action='store_true',
                   help='The provider reported a limit through a supported connection')
    p.add_argument('--request', default='', help='The request that would be sent, shown sanitised')
    p.add_argument('--out', default=None, help='Write the plan here so it can be approved later')

    p = sub.add_parser('dot-approve', help='Record the owner approval of one provider alternative')
    p.add_argument('--plan', required=True, help='The fallback plan the owner reviewed')
    p.add_argument('--provider', required=True)
    p.add_argument('--approval', required=True)
    p.add_argument('--paid-permission', action='store_true')

    p = sub.add_parser('audit', help='Recent audit events and chain verification')
    p.add_argument('--limit', type=int, default=50)

    p = sub.add_parser('backup', help='Write a verified snapshot of the state database')
    p.add_argument('--dest', type=Path, default=None, help='Backup directory; defaults to <root>/backups')
    p.add_argument('--label', default='manual')

    p = sub.add_parser('backups', help='List backups and their manifests')
    p.add_argument('--dest', type=Path, default=None)

    p = sub.add_parser('verify-backup', help='Recompute every fact a manifest records')
    p.add_argument('path', type=Path)

    p = sub.add_parser('restore', help='Restore a verified backup; refuses an unverified one')
    p.add_argument('path', type=Path)
    p.add_argument('--target', type=Path, default=None, help='Defaults to <root>/state.sqlite3')
    p.add_argument('--force', action='store_true', help='Replace an existing database')

    p = sub.add_parser('prune-backups', help='Delete old backups; never the newest')
    p.add_argument('--dest', type=Path, default=None)
    p.add_argument('--keep', type=int, default=5)
    p.add_argument('--max-age-days', type=float, default=None)

    p = sub.add_parser('serve', help='Start the loopback-only API and HUD')
    p.add_argument('--host', default=None, help='Loopback address; defaults to config server.host')
    p.add_argument('--port', type=int, default=None, help='Port; defaults to config server.port')
    p.add_argument('--no-hud', action='store_true', help='Serve the API without the HUD')
    return parser


def _credential_command(args: argparse.Namespace) -> int:
    """Guided local credential entry.

    The value is read with echo disabled and is never accepted on the command line,
    where it would land in a shell history and in the process list. Nothing here
    prints a credential: status answers with booleans.
    """
    from .core.credential_file import FileCredentialStore
    from .voice.credentials import CREDENTIAL_ENV_VARS, EnvironmentCredentialStore

    path = args.root / 'credentials.json'
    file_store = FileCredentialStore(path)
    env_store = EnvironmentCredentialStore()

    if args.action == 'status':
        rows = [
            {
                'provider_id': provider_id,
                'environment_variable': name,
                'in_environment': env_store.has(provider_id),
                'in_file': file_store.has(provider_id),
            }
            for provider_id, name in sorted(CREDENTIAL_ENV_VARS.items())
        ]
        _emit({'credential_file': str(path), 'providers': rows, 'note': 'values are never printed'})
        return EXIT_OK

    if args.provider is None:
        print('A provider id is required for this action.', file=sys.stderr)
        return EXIT_REFUSED
    if args.provider not in CREDENTIAL_ENV_VARS:
        print(f'Unknown provider: {args.provider!r}. Known: {sorted(CREDENTIAL_ENV_VARS)}', file=sys.stderr)
        return EXIT_REFUSED

    if args.action == 'set':
        import getpass

        value = getpass.getpass(f'Credential for {args.provider} (input is hidden): ')
        if not value.strip():
            print('Refused: an empty credential is not stored.', file=sys.stderr)
            return EXIT_REFUSED
        file_store.set(args.provider, value.strip())
        _emit(
            {
                'provider_id': args.provider,
                'stored': True,
                'credential_file': str(path),
                'note': 'the value was never printed and is not in this output',
            }
        )
        return EXIT_OK

    removed = file_store.clear(args.provider)
    _emit({'provider_id': args.provider, 'removed': removed})
    return EXIT_OK


def _parse_tool_arguments(pairs: list[str]) -> dict[str, str]:
    """The tool arguments of one call, given as key=value.

    The value is never echoed: a refused argument reports its name only, so a value
    that should not have been typed cannot leak into a terminal, a log or a record.
    """
    from .core.errors import ValidationFailed

    arguments: dict[str, str] = {}
    for pair in pairs:
        name, separator, value = pair.partition('=')
        if not separator or not name.strip():
            raise ValidationFailed(
                'A tool argument must be given as key=value', code='mcp_argument_not_pair'
            )
        arguments[name.strip()] = value
    return arguments


def _mcp_command(args: argparse.Namespace) -> int:
    """The owner's control over the trusted MCP servers.

    The list, the allow-list and the switches are the owner's own: they are read from
    and written to the owner's private file beside the credential file, and no
    credential is stored or printed there. The call itself is not a side door - it goes
    through the typed broker, the policy gateway, the approval service and the audit
    trail like every other effect.
    """
    from .core.paths import checked_directory
    from .mcp.call import McpCallService
    from .mcp.client import McpClient
    from .mcp.owner import SERVER_LIST_FILE, McpOwnerService, McpServerStore
    from .tasks.models import RiskLevel

    root = Path(args.root)
    data_root = checked_directory(root) if root.exists() else root
    store = McpServerStore(data_root / SERVER_LIST_FILE)
    service = McpOwnerService(store)

    if args.mcp_command == 'add':
        spec = service.add(
            args.server_id,
            args.server_command,
            args.server_args,
            risk=RiskLevel(args.risk),
            description=args.description,
        )
        _emit(
            {
                'server_id': spec.server_id,
                'command': spec.command,
                'args': list(spec.args),
                'allowed': True,
                'enabled': spec.enabled,
                'risk': spec.default_risk.value,
                'file': str(store.path),
                'note': 'the server is stored disabled; enable it when you trust it',
            }
        )
        return EXIT_OK

    if args.mcp_command in ('enable', 'disable'):
        spec = service.enable(args.server_id) if args.mcp_command == 'enable' else service.disable(args.server_id)
        _emit(
            {
                'server_id': spec.server_id,
                'allowed': True,
                'enabled': spec.enabled,
                'file': str(store.path),
            }
        )
        return EXIT_OK

    if args.mcp_command == 'remove':
        spec = service.remove(args.server_id)
        _emit({'server_id': spec.server_id, 'removed': True, 'file': str(store.path)})
        return EXIT_OK

    if args.mcp_command == 'list':
        registry = service.registry()
        rows = []
        for spec in service.servers():
            row: dict[str, Any] = {
                'server_id': spec.server_id,
                'command': spec.command,
                'args': list(spec.args),
                'allowed': True,
                'enabled': spec.enabled,
                'risk': spec.default_risk.value,
                'network': spec.network,
                'tools': [],
                'rejected_tools': [],
                'tools_status': 'disabled',
            }
            if spec.enabled:
                # A disabled server is never started, so its tools stay unknown.
                client = McpClient(spec)
                try:
                    client.initialize()
                    registry.refresh(client)
                except JarvisError as exc:
                    row['tools_status'] = 'unreachable'
                    row['tools_error'] = exc.code
                else:
                    row['tools_status'] = 'ok'
                    row['tools'] = [
                        {
                            'tool_id': tool.tool_id,
                            'name': tool.name,
                            'risk': tool.risk.value,
                            'description': tool.description[:160],
                        }
                        for tool in registry.tools(server_id=spec.server_id)
                    ]
                    row['rejected_tools'] = [
                        rejected
                        for rejected in registry.rejected_tools
                        if str(rejected.get('tool_id', '')).startswith(f'{spec.server_id}.')
                    ]
                finally:
                    client.close()
            rows.append(row)
        _emit(
            {
                'servers': rows,
                'file': str(store.path),
                'note': 'no credential is stored or printed here',
            }
        )
        return EXIT_OK

    arguments = _parse_tool_arguments(args.tool_args)
    with App.open(args.root, provider=args.provider or 'mock', local_model=args.local_model, profile=args.profile) as app:
        report = McpCallService(app=app, store=store).call(
            args.server_id,
            args.tool_name,
            arguments,
            approve=args.approve,
        )
        _emit(report)
        return EXIT_OK if report.get('outcome') == 'succeeded' else EXIT_REFUSED


def _dot_command(args: argparse.Namespace) -> int:
    """The owner-mediated Dot handoff, driven from the terminal.

    These steps never open the live database, never contact the chat service and never
    spend anything. The owner opens the one link they supplied, pastes the draft,
    presses Send in the chat and copies the reply back; JARVIS reviews the reply and
    prepares a change in a throwaway worktree for review.
    """
    from .app import source_root
    from .dot import DotHandoffService, InboundReview

    service = DotHandoffService()
    dev_root = Path(args.dev_root) if getattr(args, 'dev_root', None) else args.root / 'selfdev'

    if args.command == 'dot-open':
        if args.dry_run:
            from .dot import validate_destination

            destination = validate_destination(args.link)
            _emit({
                'destination': destination.model_dump(mode='json'),
                'opened': False,
                'attempts': 0,
                'detail': 'dry run: the link was validated and nothing was opened',
                'page_read': False,
                'sent': False,
            })
            return EXIT_OK
        outcome = service.open_destination(link=args.link)
        _emit(outcome.model_dump(mode='json'))
        return EXIT_OK if outcome.opened else EXIT_REFUSED

    if args.command == 'dot-reply':
        text = sys.stdin.buffer.read().decode('utf-8', 'replace')
        project_root = Path(args.project_root) if args.project_root else source_root()
        review = service.review(
            text=text,
            handoff_id=args.task,
            allowed_paths=list(args.allowed or []),
            project_root=project_root,
            dev_root=dev_root,
            task_id=args.task,
        )
        if review.worktree:
            report_path = dev_root / args.task / 'reports' / 'review.json'
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(review.model_dump(mode='json'), indent=2, ensure_ascii=True, default=str),
                encoding='utf-8',
            )
        _emit(review.model_dump(mode='json'))
        return EXIT_OK

    if args.command == 'dot-run':
        report_path = dev_root / args.task / 'reports' / 'review.json'
        if not report_path.is_file():
            print(f'Refused [dot_run_no_review]: there is no reviewed change at {report_path}', file=sys.stderr)
            return EXIT_REFUSED
        review = InboundReview.model_validate(json.loads(report_path.read_text(encoding='utf-8')))
        outcome = service.run_tests(
            review=review,
            owner_approved=True,
            approval_hash=args.approval,
            command=args.run_command,
        )
        _emit(outcome.model_dump(mode='json'))
        return EXIT_OK if outcome.exit_code == 0 else EXIT_REFUSED

    if args.command == 'dot-fallback':
        from .dot.status import local_status

        plan = service.fallback(
            reason=args.reason,
            current_provider_id=args.current,
            request_text=args.request,
            limit_reported=args.limit_reported,
            # The owner's own local configuration, read from the data root. No vendor is
            # contacted, so an unseen quota stays unknown.
            status_lookup=local_status(args.root),
        )
        if args.out:
            path = Path(args.out)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(plan.model_dump(mode='json'), indent=2, ensure_ascii=True, default=str),
                encoding='utf-8',
            )
        _emit(plan.model_dump(mode='json'))
        return EXIT_OK

    if args.command == 'dot-approve':
        plan_path = Path(args.plan)
        if not plan_path.is_file():
            print(f'Refused [fallback_no_plan]: there is no reviewed plan at {plan_path}', file=sys.stderr)
            return EXIT_REFUSED
        from .dot import FallbackPlan

        plan = FallbackPlan.model_validate(json.loads(plan_path.read_text(encoding='utf-8')))
        approval = service.approve_fallback(
            plan,
            args.provider,
            owner_approved=True,
            approval_hash=args.approval,
            paid_permission=args.paid_permission,
        )
        _emit(approval.model_dump(mode='json'))
        return EXIT_OK

    print(f'Unknown Dot command: {args.command}', file=sys.stderr)
    return EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == 'control':
        # No App.open(), provider call, server, or startup recovery on these routes.
        from .owner_control import bot_reply, coding_preview, local_status

        try:
            if args.control_command == 'coding-preview':
                result = coding_preview(args.root, args.coding_provider, sys.stdin.buffer)
            elif args.control_command == 'bot':
                result = bot_reply(args.root, sys.stdin.buffer)
            else:
                result = local_status(args.root)
            # ASCII-safe transport on Windows and over pipes; JSON readers recover UTF-8 text.
            print(json.dumps(result, indent=2, ensure_ascii=True))
            return EXIT_OK
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED
        except OSError:
            print('Could not read local JARVIS control input or state.', file=sys.stderr)
            return EXIT_REFUSED

    if args.command == 'handoff-preview':
        from .missions.handoff import preview

        try:
            _emit(preview(sys.stdin.buffer))
            return EXIT_OK
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED

    if args.command == 'dot-open' or args.command in (
        'dot-reply',
        'dot-run',
        'dot-fallback',
        'dot-approve',
    ):
        # Never opens the live database: a handoff step must not depend on a running
        # state, and it must not write into the owner's installation.
        try:
            return _dot_command(args)
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED
        except (OSError, ValueError) as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return EXIT_REFUSED

    if args.command == 'credential':
        # Never opens the database: a credential must not depend on a running state.
        try:
            return _credential_command(args)
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED
        except (OSError, ValueError) as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return EXIT_REFUSED

    if args.command == 'mcp':
        try:
            return _mcp_command(args)
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED
        except (OSError, ValueError) as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return EXIT_REFUSED

    if args.command == 'doctor':
        # Deliberately opens no database and creates no directory.
        report = doctor_module.run(root=args.root)
        report['config'] = Config.load().describe()
        _emit(report)
        return EXIT_OK if report['ok'] else EXIT_REFUSED

    # Backup maintenance never opens the live database: a restore must not race the
    # process that owns it, and verification must not modify what it inspects.
    if args.command in ('backups', 'verify-backup', 'restore', 'prune-backups'):
        from .storage import backup as backup_module

        try:
            if args.command == 'backups':
                _emit({'backups': backup_module.list_backups(args.dest or args.root / 'backups')})
                return EXIT_OK
            if args.command == 'verify-backup':
                report = backup_module.verify_backup(args.path)
                _emit(report)
                return EXIT_OK if report['ok'] else EXIT_REFUSED
            if args.command == 'restore':
                target = args.target or (args.root / 'state.sqlite3')
                _emit(backup_module.restore_backup(args.path, target, force=args.force))
                return EXIT_OK
            if args.command == 'prune-backups':
                removed = backup_module.prune_backups(
                    args.dest or args.root / 'backups',
                    keep=args.keep,
                    max_age_seconds=None if args.max_age_days is None else args.max_age_days * 86400,
                )
                _emit({'removed': removed})
                return EXIT_OK
        except JarvisError as exc:
            print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
            return EXIT_REFUSED
        except (OSError, ValueError) as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return EXIT_REFUSED

    try:
        # Keep legacy CLI/testing behavior separate from the owner desktop entry point.
        provider = args.provider if args.provider is not None else (
            LOCAL_WORKFLOWS if args.command == 'desktop' else 'mock'
        )
        if args.command == 'desktop' and provider == 'mock':
            raise Refused('Mock is for tests, not the desktop app. Run start_jarvis.cmd without --provider mock.',
                          code='desktop_mock_provider')
        guard = nullcontext()
        if args.command == 'desktop':
            from .desktop import single_window
            guard = single_window(args.root)
        with guard, App.open(args.root, provider=provider, local_model=args.local_model, profile=args.profile) as app:
            orchestrator = app.orchestrator

            if args.command == 'handoff-report':
                from .missions.handoff import mission_report

                mission = app.missions.get(args.mission_id)
                _emit(mission_report(mission, managed=app.mission_runner.info(args.mission_id) is not None))
                return EXIT_OK

            if args.command == 'dot-preview':
                from .dot import DotHandoffService
                from .missions.handoff import mission_report

                if args.mission:
                    mission = app.missions.get(args.mission)
                    report = mission_report(
                        mission,
                        managed=app.mission_runner.info(args.mission) is not None,
                    )
                else:
                    report = {
                        'mission_id': '-',
                        'plan_version': 0,
                        'mission_status': 'none',
                        'execution_mode': 'tracking_only',
                        'checkpoints': [],
                    }
                service = DotHandoffService(stopped=app.repos.is_stopped)
                draft = service.preview(
                    link=args.link,
                    goal=args.goal,
                    report=report,
                    handoff_id=args.mission or 'dot-handoff',
                )
                _emit(draft.model_dump(mode='json'))
                return EXIT_OK

            if args.command == 'mission-advance':
                result = app.mission_runner.advance(args.mission_id, expected_version=args.plan_version,
                                                    checkpoint_id=args.checkpoint)
                _emit(result)
                return EXIT_REFUSED if result['outcome'] == 'blocked' else EXIT_OK
            if args.command == 'mission-recover':
                _emit(app.mission_runner.recover(args.mission_id))
                return EXIT_OK
            if args.command == 'mission-show':
                _emit(app.missions.get(args.mission_id).as_dict() | {'execution': app.mission_runner.info(args.mission_id)})
                return EXIT_OK
            if args.command == 'voice':
                from .voice_console import voice_doctor, voice_turn

                if args.voice_command == 'doctor':
                    _emit(voice_doctor(app))
                    return EXIT_OK
                if args.voice_command == 'wake-once':
                    from .offline.local_wake import wake_once

                    marker = app.repos.emergency_stop_marker()
                    def wake_stopped() -> bool:
                        return app.repos.is_stopped() or marker != app.repos.emergency_stop_marker()

                    print('One-shot local wake: say Hey Jarvis or Hi Jarvis after the listening cue.',
                          file=sys.stderr, flush=True)
                    try:
                        result = wake_once(app.voice.devices, args.device,
                                           model_dir=app.root / 'offline-models' / 'whisper',
                                           stopped=wake_stopped,
                                           listening=lambda: print('Listening locally (3 seconds)…',
                                                                   file=sys.stderr, flush=True))
                    except KeyboardInterrupt:
                        print('Local wake cancelled.', file=sys.stderr)
                        return 130
                    _emit(result)
                    return EXIT_OK
                # The typed turn carries the real wake gate, the real language
                # detection, the real task and the real answer. The transcript
                # comes from the keyboard and the speaker is a fixture, so the
                # report says exactly that.
                report = voice_turn(app, args.text, wake=args.wake)
                _emit(report)
                # The exit code follows the task, not the turn: a turn the policy
                # gateway blocked is not a success, however good the answer was.
                return _exit_for(str(report.get('task_status') or ''))
            if args.command == 'status':
                _emit(orchestrator.status())
                return EXIT_OK
            if args.command == 'setup':
                # The guided setup only reads: it measures the live state and
                # prints the next command. It never installs or spends anything.
                report = app.setup.report()
                _emit(report)
                return EXIT_OK if report['ready'] else EXIT_REFUSED
            if args.command == 'capabilities':
                _emit(orchestrator.capabilities())
                return EXIT_OK
            if args.command == 'control-exercise':
                from .control.compatibility import capability_matrix
                from .control.exercise_runner import exercise_declared_workflows

                # The run exercises the declared workflows against the simulator and
                # records every run. It proves the plumbing, never an application,
                # and the report says so.
                exercises = exercise_declared_workflows(
                    app.control, app_ids=tuple(args.apps) or None
                )
                exercised = {item.app_id for item in exercises if item.exercised}
                rows = capability_matrix(ledger=app.control.exercises)
                _emit(
                    {
                        'exercises': [item.as_dict() for item in exercises],
                        'applications': [row for row in rows if row['app_id'] in exercised],
                        'ledger': str(app.control.exercises.path) if app.control.exercises.path else None,
                        'note': (
                            'Every application below carries a simulated exercise: it proves the '
                            'plumbing, never the application. No application is reported as '
                            'supported, because no application has been exercised on the owner '
                            'machine.'
                        ),
                    }
                )
                return EXIT_OK

            if args.command == 'capture':
                from .control.models import ControlTarget

                # The owner is at the keyboard, so the capture runs in a short
                # session that covers the application and nothing else. The image
                # lands in the owner workspace and the path is printed.
                adapter = app.control.adapter()
                targets = [target for target in adapter.list_targets()]
                if not targets:
                    _emit({'captured': False, 'reason': 'there is no window to capture'})
                    return EXIT_REFUSED
                wanted = str(args.capture_app or '').strip()
                chosen = None
                for target in targets:
                    if not wanted or target.app_id == wanted:
                        chosen = target
                        break
                if chosen is None:
                    _emit(
                        {
                            'captured': False,
                            'reason': f'no window of {wanted!r} is visible',
                            'available': sorted({target.app_id for target in targets}),
                        }
                    )
                    return EXIT_REFUSED
                app.control.sessions.start(
                    allowed_apps=(chosen.app_id,),
                    allowed_categories=('window',),
                    ttl_seconds=60,
                )
                try:
                    task = app.orchestrator.submit_typed_action(
                        tool_id='control.capture',
                        typed_args={
                            'target': ControlTarget(**chosen.model_dump()).model_dump(mode='json'),
                            'label': str(args.capture_label or 'capture'),
                            'adapter_id': adapter.adapter_id,
                        },
                        source='cli',
                    )
                    action = (task.get('actions') or [{}])[0]
                    if action.get('status') == 'proposed':
                        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
                    task = app.orchestrator.run(task['task']['task_id'])
                finally:
                    app.control.sessions.stop(reason='capture_done')
                rows = [
                    row for row in (task['actions'][0].get('evidence') or [])
                    if row.get('kind') == 'control_capture'
                ]
                _emit(
                    {
                        'captured': task['actions'][0]['status'] == 'succeeded',
                        'status': task['actions'][0]['status'],
                        'name': rows[0].get('ref') if rows else None,
                        'sha256': rows[0].get('checksum') if rows else None,
                        'detail': task['actions'][0].get('error_detail'),
                        'note': (
                            'The image is kept in the owner workspace. A capture proves the '
                            'plumbing and the pixels; it never proves what the owner saw on the '
                            'real screen.'
                        ),
                    }
                )
                return EXIT_OK if task['actions'][0]['status'] == 'succeeded' else EXIT_REFUSED

            if args.command == 'evaluate':
                from .evaluation import evaluate as run_evaluation
                from .providers.mock import MockProvider

                _emit(
                    run_evaluation(
                        provider=MockProvider(app.registry),
                        registry=app.registry,
                        workspace=app.workspace,
                    ).as_dict()
                )
                return EXIT_OK
            if args.command == 'recover':
                _emit(orchestrator.recover())
                return EXIT_OK
            if args.command == 'stop':
                _emit(orchestrator.emergency_stop())
                return EXIT_OK
            if args.command == 'resume':
                _emit(orchestrator.emergency_resume())
                return EXIT_OK
            if args.command == 'submit':
                _emit(orchestrator.submit(args.goal, locale=args.locale, source=args.source))
                return EXIT_OK
            if args.command == 'show':
                _emit(orchestrator.get_task(args.task_id))
                return EXIT_OK
            if args.command == 'approve':
                _emit(orchestrator.approve_action(args.action_id, args.action_hash))
                return EXIT_OK
            if args.command == 'deny':
                _emit(orchestrator.deny_action(args.action_id))
                return EXIT_OK
            if args.command == 'run':
                result = orchestrator.run(args.task_id)
                _emit(result)
                return _exit_for(result['task']['status'])
            if args.command == 'cancel':
                _emit(orchestrator.cancel(args.task_id))
                return EXIT_OK
            if args.command == 'audit':
                _emit(
                    {
                        'chain': app.audit.verify_chain(),
                        'count': app.audit.count(),
                        'events': app.audit.recent(max(1, min(args.limit, 500))),
                    }
                )
                return EXIT_OK
            if args.command == 'backup':
                from .storage import backup as backup_module

                manifest = backup_module.create_backup(
                    app.db,
                    args.dest or app.root / 'backups',
                    label=args.label,
                )
                _emit(manifest.as_dict())
                return EXIT_OK
            if args.command == 'desktop':
                from .desktop import run

                if args.native_preview:
                    return run(app, port=args.port, native=True)
                return run(app, port=args.port)
            if args.command == 'serve':
                from .api.server import serve  # imported lazily: the API extra is optional

                return serve(
                    app,
                    host=args.host,
                    port=args.port,
                    serve_hud=not args.no_hud,
                )
    except JarvisError as exc:
        print(f'Refused [{exc.code}]: {exc.message}', file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return EXIT_REFUSED

    return EXIT_OK


def _exit_for(status: str) -> int:
    if status in ('SUCCEEDED',):
        return EXIT_OK
    if status in ('NEEDS_RECONCILIATION',):
        return EXIT_UNCERTAIN
    return EXIT_REFUSED


if __name__ == '__main__':
    raise SystemExit(main())
