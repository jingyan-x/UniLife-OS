export interface HealthResponse {
  status: 'ok'
  service: 'unilife'
  api_version: '1'
}

export type Load = 'low' | 'medium' | 'high'
export interface Profile {
  id: string
  college: string
  grade: string
  major: string
  goals: string[]
  daily_energy_budget: number
  political_affiliation?: string | null
  name?: string | null
  student_id?: string | null
}
export interface Asset {
  id: string
  title: string
  kind: 'certificate' | 'transcript' | 'experience' | 'proof' | 'other'
  fields: Record<string, string>
  created_at: string
}
export interface Notice {
  id: string
  title: string
  relevance_reason: string
  deadline: string | null
  deadline_evidence: string | null
  prerequisites: { action: string; evidence: string; suggested_lead_days: number }[]
}
export interface Task {
  id: string
  title: string
  deadline: string
  estimated_minutes: number
  cognitive_load: Load
  completed: boolean
  micro_starter: { action: string; minutes: number } | null
  depends_on: string[]
}
export interface Block {
  school?: string | null
  location?: string | null
  teacher?: string | null
  id: string
  credits?: number | null
  course_id?: string | null
  course_type?: string | null
  title: string
  kind: 'class' | 'exam' | 'task' | 'buffer' | 'preference'
  start: string
  end: string
  cognitive_load: Load
}
export interface Schedule {
  course_load_reasons?: Record<string, string>
  conflicts: string[]
  tasks: Task[]
  blocks: Block[]
}
export interface Page<T> {
  items: T[]
  next_cursor: string | null
}
export interface Addition {
  title: string
  weekly_contact_minutes: number
  weekly_study_minutes: number
  cognitive_load: Load
  duration_weeks: number
  credits?: number | null
}
export interface Scenario {
  week_start: string
  additions: Addition[]
}
export interface Metrics {
  weekly_free_study_hours: number
  high_load_days: number
  weekly_rest_hours: number
}
export interface Simulation {
  baseline: Metrics
  scenario: Metrics
  delta: Metrics
  week_start: string
  assumptions: string[]
  advice: string | null
}
export type LocalControl = 'model_settings' | 'profile' | 'school_sync' | 'academic_records' |
  'submission_check' | 'ledger_csv' | 'opportunity_ics' | 'ledger_import'
export type SingleOutcome =
  | { kind: 'submission_report'; checks: { group: string; rule: string; status: string; detail: string; evidence: string }[] }
  | { kind: 'write_receipt'; summary: string }
  | { kind: 'course_load_update'; changes: { field: string; before: string; after: string }[]; unresolved: string[] }
  | { kind: 'local_control'; control: LocalControl; month: string | null }
  | { kind: 'export'; export_id: string }
  | { kind: 'missing'; items: string[] }
  | { kind: 'simulation'; request: Scenario; report: Simulation }
export type Outcome = SingleOutcome | { kind: 'actions'; items: SingleOutcome[] }
export type AgentInput = {
  session_id?: string
  workspace_view?: 'agenda' | 'assets' | 'simulation' | 'life' | 'campus' | 'settings'
  view_week?: string
  text?: string
  file_ids?: string[]
  simulation?: Scenario
  action?: 'reschedule_overdue_tasks' | 'assess_course_load'
}
export type AgentRequest = AgentInput & { request_id: string }
export interface Approval {
  run_id: string
  task_id: string
  revision: number
  summary: string
  diff: { field: string; before: unknown; after: unknown }[]
}
export type RunEvent =
  | { type: 'memory_suggestion'; payload: { memory: ChatMemory } }
  | { type: 'plan'; payload: { steps: string[] } }
  | { type: 'tool_start'; payload: { call_id: string; tool: string } }
  | { type: 'tool_result'; payload: { call_id: string; tool?: string; ok: boolean; summary: string } }
  | { type: 'hitl_required'; payload: Approval }
  | { type: 'token'; payload: { text: string } }
  | { type: 'done'; payload: { status: 'completed' | 'cancelled'; result?: Outcome | null } }
  | { type: 'error'; payload: { code: string; message: string } }

export interface ChatMemory {
  id: string
  session_id: string
  request_id: string
  kind: 'unavailable' | 'preference' | 'fact'
  status: 'pending' | 'saved' | 'ignored' | 'undone'
  title: string
  evidence: string
  weekdays: number[]
  start_minute: number | null
  end_minute: number | null
}
export interface SessionSummary {
  id: string
  title: string
}
export interface SessionHistory extends SessionSummary {
  turns: {
    request_id: string
    user_text: string
    assistant_text: string
    status: string
    result?: Outcome | null
  }[]
  memories: ChatMemory[]
}
