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

export interface SystemStats {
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

export interface ApiError {
  error_code: string;
  message: string;
}
