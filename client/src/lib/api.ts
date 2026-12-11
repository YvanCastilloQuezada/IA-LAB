export type ApiHealth = { status: string; service: string; version: string };

export type GpuDevice = {
  uuid: string;
  name: string;
  memory_total_mib: number | null;
  memory_used_mib: number | null;
  memory_free_mib: number | null;
  utilization_percent: number | null;
  temperature_c: number | null;
  driver_version: string | null;
  performance_state: string | null;
  fan_percent: number | null;
  power_draw_w: number | null;
  graphics_clock_mhz: number | null;
  sm_clock_mhz: number | null;
  memory_clock_mhz: number | null;
  pcie_link_generation: number | null;
  pcie_link_width: number | null;
  processes: GpuProcess[];
  processes_available: boolean;
};

export type GpuProcess = {
  pid: number | null;
  name: string | null;
  memory_used_mib: number | null;
};

export type GpuSnapshot = {
  available: boolean;
  source: string;
  captured_at: string;
  reason?: string;
  processes_reason?: string | null;
  devices: GpuDevice[];
};

export type RuntimeStatus = {
  id: string;
  label: string;
  base_url: string;
  gpu_uuid: string | null;
  gpu_assignment_status: "declared_unverified" | "unconfigured" | "listener_unavailable" | "listener_pid_unavailable" | "listener_not_found" | "ambiguous_listener" | "gpu_telemetry_unavailable" | "no_gpu_devices" | "process_telemetry_unavailable" | "process_not_found" | "process_tree_incomplete" | "ambiguous_gpu" | "matched" | "mismatch";
  observed_gpu_uuid: string | null;
  listener_pid: number | null;
  gpu_process_pid: number | null;
  runtime_processes: Array<{ pid: number; parent_pid: number | null; descendant_observed: boolean; executable_name: string | null; process_name: string | null; identity_available: boolean; start_time_ticks?: number | null }>;
  gpu_assignment_reason: string | null;
  gpu_assignment_observed_at: string | null;
  gpu_assignment_source: string;
  enabled: boolean;
  healthy: boolean;
  health_status?: number;
  models: string[];
  models_status?: number;
  error?: string;
};

export type RuntimeList = { configured: number; runtimes: RuntimeStatus[] };
export type AvailableModel = {
  id: string;
  runtime_id: string;
  runtime_label: string;
  gpu_uuid: string | null;
  gpu_assignment_status: "declared_unverified" | "unconfigured" | "listener_unavailable" | "listener_pid_unavailable" | "listener_not_found" | "ambiguous_listener" | "gpu_telemetry_unavailable" | "no_gpu_devices" | "process_telemetry_unavailable" | "process_not_found" | "process_tree_incomplete" | "ambiguous_gpu" | "matched" | "mismatch";
};
export type ModelList = { models: AvailableModel[] };
export type ChatRole = "system" | "user" | "assistant";
export type ChatMessageInput = { role: ChatRole; content: string };
export type ChatRequest = {
  runtime_id: string;
  model: string;
  messages: ChatMessageInput[];
  temperature?: number;
  top_p?: number;
  top_k?: number;
  min_p?: number;
  repeat_penalty?: number;
  max_tokens?: number;
};
export type ChatResult = {
  runtime_id: string;
  upstream_status: number;
  response: Record<string, unknown>;
};


export type ProjectMemorySection = { id: string; title: string; description: string; tasks: string[] };
export type ProjectMemoryModule = { id: string; title: string; description: string; sections: ProjectMemorySection[] };
export type ProjectMemoryItem = {
  item_id: string; module_id: string; section_id: string; task: string; status: string;
  notes: string; next_action: string; evidence: string[]; decision: string; updated_at: string;
  objective: string; work_description: string; expected_outcome: string; acceptance_criteria: string[];
  maturity: "initial" | "basic" | "intermediate" | "advanced" | "strengthened" | "integrated" | "consolidated";
  owner_type: "unassigned" | "human" | "agent" | "team"; owner_id: string; priority: number;
  planned_start: string; planned_finish: string; duration_days: number | null;
  actual_start: string; actual_finish: string; dependencies: string[]; milestone: boolean;
};
export type ProjectMemoryEvent = { id: number; item_id: string; created_at: string; event: Record<string, unknown> };
export type ProjectActivityEvent = {
  id: number; event_type: string; source: string; summary: string; work_item_id: string | null;
  actor_type: string; actor_id: string | null; session_id: string | null; runtime_id: string | null;
  model_id: string | null; process_pid: number | null; gpu_uuid: string | null;
  confidence: number; payload: Record<string, unknown>; created_at: string;
};
export type ProjectActivityEventInput = Omit<ProjectActivityEvent, "id" | "created_at">;
export type ProjectScheduleItem = {
  item_id: string; duration_days: number; early_start_day: number; early_finish_day: number;
  late_start_day: number; late_finish_day: number; total_float_days: number; critical: boolean;
};
export type ProjectSchedule = {
  complete: boolean; duration_unit: "calendar_days_inclusive"; project_duration_days: number | null;
  critical_path: string[]; critical_items: string[]; items: ProjectScheduleItem[]; missing_duration_items: string[];
  invalid_dependencies: Array<{ item_id: string; detail: string }>; message: string;
};
export type ProjectScheduleBaseline = {
  baseline_id: string; name: string; note: string; snapshot_sha256: string; created_at: string;
};
export type ProjectScheduleVarianceItem = {
  item_id: string; task: string;
  state: "missing_current_item" | "discarded" | "finished" | "in_progress" | "start_delayed" | "finish_overdue" | "in_progress_overdue" | "not_started" | "new_after_baseline";
  baseline_start: string | null; baseline_finish: string | null;
  actual_start: string | null; actual_finish: string | null;
  start_variance_days: number | null; finish_variance_days: number | null;
  milestone: boolean;
};
export type ProjectScheduleVariance = {
  baseline_id: string; baseline_name: string; as_of: string;
  items: ProjectScheduleVarianceItem[];
  counts: Record<string, number>; message: string;
};
export type ReplanProposalSummary = {
  proposal_id: string; baseline_id: string; created_at: string; snapshot_sha256: string;
  decision: "pending" | "approved" | "rejected";
  summary: { delayed_trigger_count: number; impacted_item_count: number; critical_delayed_item_ids: string[]; critical_path_affected: boolean };
};
export type ReplanProposal = {
  proposal_id: string; baseline_id: string; baseline_name: string; as_of: string;
  created_at: string; snapshot_sha256: string;
  analysis: ReplanProposalSummary["summary"];
  impacted_items: Array<{
    item_id: string; task: string; state: string; trigger: boolean;
    critical_at_baseline: boolean; milestone: boolean; baseline_start: string;
    baseline_finish: string; delayed_predecessors: string[];
    observable_facts: string[]; unknowns: string[];
  }>;
  recommendations: string[];
  rescheduling_scenarios: Array<{ scenario: string; status: string; candidate_dates: null; missing_inputs: string[]; assumptions: string[] }>;
  decision_boundary: string;
  decision: "pending" | "approved" | "rejected" | { decision: string; rationale?: string; decided_at?: string };
};
export type ProjectMemorySnapshot = {
  version: number; storage: string; database: string; modules: ProjectMemoryModule[];
  items: ProjectMemoryItem[]; events: ProjectMemoryEvent[]; activity_events: ProjectActivityEvent[];
};

export class ApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

const configuredBaseUrl = import.meta.env.VITE_IA_LAB_API_URL?.trim();
const API_BASE_URL = (configuredBaseUrl || "http://localhost:8101").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch (error) {
    throw new ApiError(
      error instanceof Error ? error.message : "No se pudo conectar con IA-LAB API",
      0,
      error,
    );
  }

  const raw = await response.text();
  let payload: unknown = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      throw new ApiError("La API devolvió una respuesta que no es JSON válido", response.status, raw);
    }
  }

  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload
      ? (payload as { detail: unknown }).detail
      : payload;
    const message = typeof detail === "string" ? detail : `Error HTTP ${response.status}`;
    throw new ApiError(message, response.status, detail);
  }
  return payload as T;
}

export const iaLabApi = {
  health: () => request<ApiHealth>("/api/health"),
  gpus: () => request<GpuSnapshot>("/api/system/gpus"),
  runtimes: () => request<RuntimeList>("/api/runtimes"),
  models: () => request<ModelList>("/api/models"),
  chat: (body: ChatRequest) => request<ChatResult>("/api/chat/completions", {
    method: "POST",
    body: JSON.stringify({ ...body, stream: false }),
  }),
  projectMemory: () => request<ProjectMemorySnapshot>("/api/project-memory"),
  projectSchedule: () => request<ProjectSchedule>("/api/project-memory/schedule"),
  projectScheduleBaselines: () => request<{ baselines: ProjectScheduleBaseline[] }>("/api/project-memory/schedule/baselines"),
  createProjectScheduleBaseline: (body: { name: string; note?: string }) => request<{ baseline_id: string; name: string; note: string; created_at: string; item_count: number; excluded_item_count: number; project_duration_days: number; critical_path: string[]; snapshot_sha256: string; immutable: boolean }>("/api/project-memory/schedule/baselines", { method: "POST", body: JSON.stringify(body) }),
  projectScheduleVariance: (baselineId: string) => request<ProjectScheduleVariance>("/api/project-memory/schedule/baselines/" + encodeURIComponent(baselineId) + "/variance"),
  createReplanProposal: (baselineId: string) => request<ReplanProposal>(`/api/project-memory/schedule/baselines/${encodeURIComponent(baselineId)}/proposals`, { method: "POST" }),
  listReplanProposals: () => request<{ proposals: ReplanProposalSummary[] }>("/api/project-memory/schedule/proposals"),
  getReplanProposal: (proposalId: string) => request<ReplanProposal>(`/api/project-memory/schedule/proposals/${encodeURIComponent(proposalId)}`),
  decideReplanProposal: (proposalId: string, decision: "approved" | "rejected", rationale: string) => request<{ proposal_id: string; decision: string; schedule_applied: false; message: string }>(`/api/project-memory/schedule/proposals/${encodeURIComponent(proposalId)}/decision`, { method: "POST", body: JSON.stringify({ decision, rationale }) }),
  updateProjectMemoryItem: (itemId: string, body: Partial<ProjectMemoryItem>) => request<ProjectMemoryItem>(`/api/project-memory/items/${encodeURIComponent(itemId)}`, {
    method: "PUT", body: JSON.stringify(body),
  }),
  appendProjectActivityEvent: (body: ProjectActivityEventInput) => request<{ id: number; created_at: string; recorded: boolean }>("/api/project-memory/activity-events", {
    method: "POST", body: JSON.stringify(body),
  }),
};
