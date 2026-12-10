/**
 * Types mirroring the loopback API responses.
 *
 * These are hand-written rather than generated so the HUD fails loudly at compile time
 * when the backend contract changes.
 */

export type TaskStatus =
  | 'RECEIVED'
  | 'PLANNED'
  | 'WAITING_APPROVAL'
  | 'QUEUED'
  | 'RUNNING'
  | 'VERIFYING'
  | 'SUCCEEDED'
  | 'BLOCKED'
  | 'FAILED'
  | 'CANCELLED'
  | 'NEEDS_RECONCILIATION';

export type ActionStatus =
  | 'proposed'
  | 'approved'
  | 'denied'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'uncertain'
  | 'cancelled';

export type CoreState =
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'working'
  | 'paused'
  | 'disconnected';

export interface SessionInfo {
  owner_id: string;
  csrf_token: string;
  expires_at: number;
}

export interface GpuDevice {
  name: string;
  vram_total_bytes: number;
  vram_free_bytes: number;
  driver: string;
}

export interface NetworkTotals {
  received_bytes: number;
  sent_bytes: number;
  sampled_at: number;
}

export interface SystemStats {
  network_totals?: NetworkTotals | null;
  os: string;
  os_release: string;
  os_version: string;
  machine: string;
  python: string;
  logical_cpus: number;
  physical_cores: number | null;
  cpu_percent: number | null;
  ram_total_bytes: number | null;
  ram_available_bytes: number | null;
  ram_percent: number | null;
  disk_anchor: string;
  disk_total_bytes: number;
  disk_free_bytes: number;
  gpu: GpuDevice[] | 'none_detected' | 'not_probed';
  vram_bytes: number | null;
  profile: string;
  profile_reason: string;
  probes: Record<string, boolean>;
  audio: string;
  network: string;
  provider: string;
  network_requests: boolean;
}

export interface ProviderInfo {
  provider_id: string;
  selected: boolean;
  title: string;
  inference: boolean;
  network: boolean;
  live_audio: boolean;
  streaming: boolean;
  languages: string[];
  healthy: boolean;
  detail: string;
}

export interface TaskSummary {
  task_id: string;
  status: TaskStatus;
  goal: string;
  locale: string;
  source: string;
  created_at: number;
  updated_at: number;
  error_code: string | null;
}

export interface Counts {
  tasks: number;
  actions: number;
  approvals: number;
  evidence: number;
  audit_events: number;
}

export interface AuditChain {
  intact: boolean;
  broken_at: number | null;
  checked: number;
}

export interface StatusResponse {
  provider: string;
  profile: string;
  /** The version of the running build. */
  version?: string;
  providers: ProviderInfo[];
  stopped: boolean;
  stopped_at: number | null;
  stopped_by: string | null;
  tasks: TaskSummary[];
  counts: Counts;
  audit: { count: number; chain: AuditChain };
  workspace: string;
  audio: string;
  voice: string;
  browser: string;
  memory: string;
  cancelled_tasks?: string[];
  in_flight_tasks?: string[];
  note?: string;
}

export interface Evidence {
  evidence_id: string;
  action_id: string | null;
  kind: string;
  source: string;
  observed_at: number;
  ref: string | null;
  checksum: string | null;
  verifier: string;
  result: 'pass' | 'fail';
  detail: string | null;
}

export interface Approval {
  approval_id: string;
  action_id: string;
  owner_id: string;
  action_hash: string;
  scope: string;
  nonce: string;
  decision: string;
  created_at: number;
  expires_at: number;
  consumed_at: number | null;
}

export interface ExecutionResult {
  action_id: string;
  status: string;
  started_at: number;
  finished_at: number | null;
  output: Record<string, unknown>;
  evidence_ids: string[];
  cost: number;
  provider_id: string | null;
  error_code: string | null;
  retryable: boolean;
}

export interface ActionView {
  action_id: string;
  seq: number;
  tool_id: string;
  tool_version: string;
  specialist?: string | null;
  typed_args: Record<string, unknown>;
  risk: string;
  target: string | null;
  effects: string[];
  estimated_cost: number;
  idempotency_key: string;
  expires_at: number;
  action_hash: string;
  status: ActionStatus;
  result: ExecutionResult | null;
  evidence: Evidence[];
  approvals: Approval[];
}

export interface TaskRecord {
  task_id: string;
  owner_id: string;
  locale: string;
  goal: string;
  source: string;
  status: TaskStatus;
  plan_version: number;
  plan_hash: string | null;
  provider_id: string | null;
  limits: Record<string, number>;
  error_code: string | null;
  error_detail: string | null;
  created_at: number;
  updated_at: number;
}

export interface AuditEvent {
  seq: number;
  event_id: string;
  ts: number;
  task_id: string | null;
  action_id: string | null;
  event: string;
  decision: string | null;
  reason: string | null;
  actor: string;
  metadata: Record<string, unknown>;
  entry_hash: string;
}

export interface TaskView {
  task: TaskRecord;
  actions: ActionView[];
  audit: AuditEvent[];
}

export interface ToolInfo {
  tool_id: string;
  version: string;
  title: string;
  risk: string;
  effects: string[];
  writes_file: boolean;
  idempotent: boolean;
  max_output_bytes: number;
}

export interface Capabilities {
  phase: number;
  profile: string;
  tools: ToolInfo[];
  providers: ProviderInfo[];
  risk_policy: Record<string, string>;
  limits: Record<string, number>;
  locales: string[];
  not_configured: string[];
}

export interface AuditResponse {
  chain: AuditChain;
  count: number;
  events: AuditEvent[];
}

// -------------------------------------------------------------------- providers
export interface ProviderSettings {
  provider_id: string;
  title: string;
  /** 'present' or 'missing'. The value itself is never sent to the HUD. */
  credential: string;
  owner_enabled: boolean;
  transport_available: boolean;
  live_audio: boolean;
  languages: string[];
  spending_cap: number;
  spent: number;
  /** True when a request on this path can be billed. */
  can_incur_charges: boolean;
  free_tier_verified?: boolean;
  gemini_readiness?: string;
  gemini_readiness_message?: string | null;
  /** Why the provider cannot be used, in the owner's words. Empty when it can. */
  blocked_reason: string;
  is_primary: boolean;
}

export interface ProviderSettingsRequest {
  owner_enabled?: boolean;
  spending_cap?: number;
  credential?: string;
  clear_credential?: boolean;
}

/**
 * A coding request the server recorded. `text` is exactly what will be sent, so the
 * owner reads the server's copy rather than a local approximation of it.
 */
export interface CodingPreview {
  approval_id: string;
  provider_id: string;
  destination: string;
  text: string;
  /** What was removed from the request before it was recorded. */
  redactions: string[];
  sent: boolean;
  note: string;
}

// --------------------------------------------------------------------- control
export interface ControlSession {
  session_id: string;
  owner_id: string;
  created_at: number;
  expires_at: number;
  max_actions: number;
  actions_used: number;
  allowed_apps: string[];
  allowed_origins: string[];
  allowed_categories: string[];
  state: string;
  lease_holder: string | null;
  last_action: string | null;
  last_error: string | null;
}

export interface ControlAdapterInfo {
  available: boolean;
  detail: string;
  features: Record<string, boolean>;
}

export interface ControlStatus {
  default_adapter: string;
  adapters: Record<string, ControlAdapterInfo>;
  session: ControlSession | null;
  controller_on: boolean;
  note?: string;
}

export interface ControlApp {
  app_id: string;
  name: string;
  exe_path: string | null;
  publisher: string | null;
  version: string | null;
  installed: boolean;
  capability_status: string;
  /** True when a reviewed adapter exists, so a session scoped to it can drive something. */
  adapter_available: boolean;
  note: string;
  source: string;
}

export interface ControlTarget {
  target_id: string;
  app_id: string;
  kind: string;
  pid: number | null;
  hwnd: number | null;
  window_title: string | null;
  process_name: string | null;
  geometry: { left: number; top: number; width: number; height: number } | null;
  dpi_scale: number;
  foreground: boolean;
  selector: string | null;
  url: string | null;
}

// -------------------------------------------------------------------- selfdev
export interface SelfDevGap {
  gap_id: string;
  requirement_id: string;
  title: string;
  priority: string;
  phase: string;
  status: 'implemented' | 'partial' | 'unverified' | 'unimplemented';
  reason: string;
  evidence: string[];
  suggested_paths: string[];
  acceptance: string;
  needs_owner_credential: boolean;
  low_risk: boolean;
}

export interface SelfDevProviderInfo {
  provider_id: string;
  configured: boolean;
  available: boolean;
  status: string;
  detail: string;
  model: string | null;
  transport: string;
}

export interface SelfDevStatus {
  providers: SelfDevProviderInfo[];
  workspace_root: string;
  project_root: string;
  note?: string;
}

export interface SelfDevGaps {
  gaps: SelfDevGap[];
  counts: Record<string, number>;
}

export interface SelfDevBundle {
  bundle_id: string;
  gap_id: string;
  provider_id: string;
  status: string;
  summary: string;
  workspace: string;
  branch: string;
  base_commit: string;
  changed_files: string[];
  diff: string;
  test_command: string;
  test_results: { exit_code: number; isolation_ok: boolean; duration_seconds: number }[];
  secret_scan: { clean: boolean };
  rollback_plan: string;
  errors: string[];
  requires_owner_review: boolean;
  activated: boolean;
  merged: boolean;
}

export interface ApiError {
  error_code: string;
  message: string;
}

export interface Mission {
  notes?: string | null;
  execution?: {
    provider_id: string; model_id: string | null; spent_seconds: number; max_seconds: number;
    interrupted: boolean; running: boolean;
  } | null;
  mission_id: string;
  goal: string;
  status: string;
  plan_version: number;
  ready_to_complete: boolean;
  progress: { total: number; settled: number; verified: number; percent: number };
  checkpoints: Array<{
    checkpoint_id: string; title: string; status: string; task_id?: string | null;
    detail: string | null; evidence_count: number;
  }>;
}

export interface Workflow {
  workflow_id: string;
  name: string;
  steps: string[];
  status: string;
  version: number;
  content_version: number;
  version_count: number;
  disabled: boolean;
  is_reusable: boolean;
  awaiting_decision: boolean;
  changes: { added: string[]; removed: string[] };
}

// --------------------------------------------------------------------- mobile
export interface MobileBindAuthorisation {
  bind_host: string;
  owner_id: string;
  reason: string;
  authorised_at: number;
  expires_at: number;
  revoked_at: number | null;
}

export interface MobileBindStatus {
  loopback_only_by_default: boolean;
  authorisation: MobileBindAuthorisation | null;
  recorded_authorisations: MobileBindAuthorisation[];
  policy?: Record<string, unknown>;
  note?: string;
}
// ---------------------------------------------------------------------- voice
export interface VoiceProviderRow {
  provider_id: string;
  title: string;
  credential: 'present' | 'missing';
  owner_enabled: boolean;
  transport_available: boolean;
  live_audio: boolean;
  languages: string[];
  spending_cap: number;
  spent: number;
  can_incur_charges: boolean;
  blocked_reason: string;
  is_primary: boolean;
}

export interface VoiceTransportRow {
  state: string;
  detail: string;
  authorised: boolean;
  opened_sessions: number;
  live_sessions: number;
  evidence: string;
}

export interface VoiceStatus {
  providers: VoiceProviderRow[];
  transports: Record<string, VoiceTransportRow>;
  devices: { backend: string; state: string; detail: string; device_count: number };
  wake: { phrases: string[]; typed_turn: string; acoustic_detector: string; acoustic_detail: string };
  usage: Record<string, unknown>;
  capabilities: Record<string, unknown>;
  live_sessions: number;
  note: string;
}

export interface VoiceTurnRecord {
  /** What the agent did with the turn. */
  status: string;
  /** What happened to the task: succeeded, awaiting_approval, uncertain, blocked, in_progress, ignored or refused. */
  outcome: string;
  wake_triggered: boolean;
  wake_mode: string;
  transcript: string;
  transcript_source: string;
  goal: string;
  answer: string;
  reply_language: string;
  task_id: string | null;
  task_status: string | null;
  task_error_code: string | null;
  task_error_detail: string | null;
  actions: Array<{
    action_id: string;
    tool_id: string;
    risk: string;
    status: string;
    action_hash: string;
    error_code: string | null;
  }>;
  spoken_chunks: number;
  speaker: string;
  audio_written: boolean;
  reason: string;
}

export interface BuiltInPlugin {
  id: string;
  name: string;
  enabled: boolean;
  description: string;
}

export interface DotHandoffPreview {
  handoff_id: string;
  destination: { url: string };
  text: string;
  sent: boolean;
  dispatched: boolean;
  redactions: string[];
}

export interface DotReplyPreview {
  handoff_id: string;
  kind: string;
  text: string;
  rejected: string[];
  auto_run: boolean;
  activated: boolean;
}
