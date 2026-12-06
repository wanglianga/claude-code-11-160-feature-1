// 与后端 app/serializers.py 对应的前端类型（按实际使用字段定义）

export type Role = 'ad' | 'director' | 'script' | 'wardrobe' | 'props' | 'editor'

export interface UserInfo {
  id: number
  username: string
  display_name: string
  role: Role
  dept: string | null
}

export interface DemoAccount {
  username: string
  password: string
  display_name: string
  role: Role
  title: string
  duty: string
}

export interface Day {
  id: number
  date: string
  label: string
  status: 'active' | 'closed' | string
  note: string
  created_at: string
}

export interface Character {
  id: number
  code: string
  name: string
  profile: string
}

export interface Asset {
  id: number
  code: string
  name: string
  kind: 'prop' | 'costume' | 'character' | string
  owner_dept: string
  shared: boolean
  description: string
  reference_image: string | null
}

export interface StoryState {
  id: number
  scene_id: number
  code: string
  label: string
  story_order: number
  description: string
}

export interface ConfirmationPerson {
  user_id: number
  user_name: string
  username: string
  role: string
  dept: string | null
  result: 'confirmed' | 'mismatch'
  note: string
  image_url: string | null
  evidence_kind: string
  created_at: string
  id: number
}

export interface ReqState {
  requirement_id: number
  status: 'pending' | 'confirmed' | 'mismatch' | 'disputed' | 'stale' | string
  status_label: string
  cutoff: string | null
  valid_count: number
  superseded_count: number
  people: ConfirmationPerson[]
  change_count: number
}

export interface Requirement {
  id: number
  scene_id: number
  state_id: number
  code: string
  category: 'character' | 'costume' | 'prop' | 'action' | string
  title: string
  detail: string
  owner_dept: string
  sort_order: number
  active: boolean
  reference_image: string | null
  character_id: number | null
  asset_id: number | null
  asset: Asset | null
  character: Character | null
  state?: ReqState
}

export interface Scene {
  id: number
  code: string
  title: string
  story_order: number
  location: string
  time_label: string
  synopsis: string
  script_text: string
  reference_image: string | null
  states: StoryState[]
  requirements: Requirement[]
}

export interface ScriptBundle {
  scenes: Scene[]
  characters: Character[]
  assets: Asset[]
  days: Day[]
}

export interface ExceptionInfo {
  id: number
  shot_id: number
  shot_code: string | null
  shot_description: string | null
  requirement_id: number
  requirement_code: string | null
  requirement_title: string | null
  scene_code: string | null
  director_id: number
  director_name: string | null
  reason: string
  scope_note: string
  status: 'active' | 'revoked' | string
  applies_now: boolean
  created_at: string
  revoked_at: string | null
  revoke_reason: string
}

export interface EvalItem {
  requirement: Requirement
  state: ReqState
  exception: ExceptionInfo | null
  covered: boolean
  covered_by_exception: boolean
}

export interface Evaluation {
  shot_id: number
  can_start: boolean
  required_count: number
  confirmed_count: number
  exception_count: number
  blockers: {
    requirement_id: number
    code: string
    title: string
    category: string
    owner_dept: string
    status: string
    status_label: string
  }[]
  items: EvalItem[]
}

export interface Shot {
  id: number
  scene_id: number
  state_id: number
  code: string
  seq: number
  shot_size: string
  description: string
  planned_order: number
  status: string
  created_at: string
  scene_code: string | null
  scene_title: string | null
  scene_story_order: number | null
  state_label: string | null
  state_code: string | null
  evaluation?: Evaluation
}

export interface FieldNote {
  id: number
  day_id: number
  take_id: number | null
  author_id: number
  author_name: string
  kind: string
  content: string
  created_at: string
}

export interface Take {
  id: number
  shot_id: number
  day_id: number
  take_no: number
  code: string
  operator_id: number | null
  operator_name: string | null
  started_at: string
  stopped_at: string | null
  status: 'recording' | 'stopped' | string
  actual_performance: string
  usable_range: string
  deviation: string
  verdict: 'recorded' | 'usable' | 'retake' | 'failed' | string
  review_status: 'normal' | 'pending_review' | 'cleared' | 'reshoot' | string
  review_note: string
  exception_snapshot: {
    requirement_id: number
    requirement_code: string
    requirement_title: string
    exception_id: number
    exception_reason: string
  }[]
  created_at: string
  shot_code: string | null
  shot_description: string | null
  shot_size: string | null
  scene_id: number
  scene_code: string | null
  scene_title: string | null
  story_order: number | null
  state_id: number
  state_label: string | null
  day_date: string | null
  notes: FieldNote[]
}

export interface Change {
  id: number
  day_id: number
  asset_id: number | null
  asset_name: string | null
  requirement_id: number | null
  requirement_title: string | null
  registered_by: number
  registered_by_name: string
  kind: string
  title: string
  description: string
  before_desc: string
  after_desc: string
  occurred_at: string
  registered_at: string
  reported_late: boolean
  found_note: string
  affected_requirement_ids: number[]
}

export interface ReqTodo {
  requirement_id: number
  code: string
  title: string
  category: string
  owner_dept: string
  scene_code: string
  state_label: string
  status: string
  status_label: string
}

export interface BoardStats {
  shot_count: number
  take_count: number
  recording_count: number
  pending_review_count: number
  disputed_count: number
  todo_count: number
}

export interface Board {
  day: Day
  shots: Shot[]
  disputed: { requirement: Requirement; shot_ids: number[] }[]
  pending_takes: Take[]
  recording_take: Take | null
  requirement_todos: ReqTodo[]
  stats: BoardStats
}

export interface Todos {
  user: UserInfo
  requirement_todos: ReqTodo[]
  review_todos: Take[]
  recording_take: Take | null
  counts: { requirement: number; review: number }
}

export interface ReviewNodeShot {
  shot: Shot
  takes: Take[]
  usable_count: number
  has_pending: boolean
  has_failed: boolean
  has_exception: boolean
}

export interface StoryNode {
  scene_id: number
  scene_code: string
  scene_title: string
  story_order: number
  location: string
  time_label: string
  reference_image: string | null
  state_id: number
  state_code: string
  state_label: string
  state_description: string
  chain_status: 'connected' | 'review' | 'missing' | string
  shots: ReviewNodeShot[]
}

export interface ReviewBundle {
  day_id: number
  story_nodes: StoryNode[]
  shoot_order: Take[]
  summary: {
    node_count: number
    connected: number
    review: number
    missing: number
    take_count: number
    pending_count: number
    failed_count: number
  }
}

export interface Checkpoint {
  beat: string
  title: string
  passed: boolean
  expectation: string
  actual: string
  extra: Record<string, unknown>
}

export interface DemoReport {
  title: string
  day: Day
  all_checkpoints_passed: boolean
  checkpoints: Checkpoint[]
  final: {
    permissions: {
      shot_code: string
      scene: string
      state: string
      can_start: boolean
      required: number
      confirmed: number
      exceptions: number
      blockers: string[]
    }[]
    pending_review_takes: { code: string; shot: string; review_status: string; review_note: string }[]
    department_todos: ReqTodo[]
    review_todos_count: number
    stats: BoardStats
    story_chain: ReviewBundle['summary']
    shoot_order_codes: string[]
  }
}

export interface SimRow {
  start_no: number
  changed_codes: string[]
  fresh_checks: number
  reused_bindings: number
  evaluations: number
  wait_seconds: number
  note: string
}

export interface SimulationResult {
  title: string
  assumptions: Record<string, number | string>
  adopted_protocol: string
  full_check: {
    name: string
    confirm_events: number
    new_observations: number
    reused_bindings: number
    model_wait_seconds: number
    model_wait_minutes: number
    rows: { start_no: number; checked_items: number; confirm_events: number; wait_seconds: number }[]
    drawback: string
  }
  reuse: {
    name: string
    confirm_events: number
    first_binding: number
    supplementary_after_changes: number
    new_observations: number
    reused_bindings: number
    item_start_evaluations: number
    check_wait_seconds: number
    check_wait_minutes: number
    maintenance_seconds: number
    maintenance_minutes: number
    total_overhead_seconds: number
    total_overhead_minutes: number
    rows: SimRow[]
    change_log: {
      before_start: number
      changed_items: string[]
      registered_by_dept: string
      propagated_requirements: string[]
      registration_seconds: number
      propagation_seconds: number
      timing: string
    }[]
    boundary_rules: string[]
  }
  comparison: {
    confirm_event_reduction: number
    confirm_event_ratio: number
    wait_reduction_minutes: number
    headline: string
  }
}

// ===================== 多机位素材交接 =====================

export interface ClipMapping {
  id: number
  clip_id: number
  take_id: number | null
  take_code: string | null
  start_sec: number
  end_sec: number
  status: 'confirmed' | 'unassigned' | string
  note: string
}

export interface ClipApproval {
  id: number
  card_id: number
  source_clip_id: number | null
  recipient_id: number
  recipient_name: string | null
  director_id: number
  director_name: string | null
  start_sec: number
  end_sec: number
  reason: string
  status: 'active' | 'revoked' | string
  created_at: string
  revoked_at: string | null
  revoke_reason: string
}

export interface CardClipInfo {
  id: number
  card_id: number
  clip_no: number
  original_code: string
  display_name: string
  duration_seconds: number
  source_card_code: string
  source_machine: string
  mappings: ClipMapping[]
  confirmed_ranges: [number, number][]
  unassigned_ranges: [number, number][]
  approvals: ClipApproval[]
}

export interface CameraCardInfo {
  id: number
  card_code: string
  machine: string
  label: string
  note: string
  total_seconds: number
  clips: CardClipInfo[]
  clip_count: number
}

export interface HandoffClipInfo {
  id: number
  handoff_id: number
  source_clip_id: number
  source_clip_code: string
  source_card_code: string
  source_machine: string
  source_start: number
  source_end: number
  selected_start: number
  selected_end: number
  margin_before: number
  margin_after: number
  pkg_index: number
  seconds: number
  linked_take_id: number | null
  linked_take_code: string | null
}

export interface DeliveryReceiptInfo {
  id: number
  handoff_id: number
  recipient_id: number
  recipient_name: string | null
  received_seconds: number
  note: string
  created_at: string
}

export interface HandoffInfo {
  id: number
  handoff_no: string
  card_id: number
  card_code: string | null
  machine: string | null
  recipient_id: number
  recipient_name: string | null
  created_by: number
  created_by_name: string | null
  organize_mode: 'whole_card' | 'clip' | string
  status: 'draft' | 'issued' | 'received' | string
  payload_seconds: number
  note: string
  issued_at: string | null
  created_at: string
  package_clips: HandoffClipInfo[]
  receipts: DeliveryReceiptInfo[]
}

export interface ClipGap {
  id: number
  handoff_id: number | null
  source_clip_id: number
  source_card_code: string
  source_machine: string
  gap_start: number
  gap_end: number
  reporter_id: number
  reporter_name: string | null
  detail: string
  resolved: boolean
  created_at: string
}

export interface ExpansionRequestInfo {
  id: number
  card_id: number
  source_clip_id: number | null
  source_clip_code: string | null
  recipient_id: number
  recipient_name: string | null
  start_sec: number
  end_sec: number
  reason: string
  status: 'open' | 'granted' | 'fulfilled' | 'rejected' | string
  director_id: number | null
  director_name: string | null
  decision_note: string
  created_at: string
  decided_at: string | null
}

export interface EditorInfo {
  id: number
  username: string
  display_name: string
  role: 'editor' | string
}

export interface HandoffBoard {
  editors: EditorInfo[]
  margin_seconds: number
  cards: CameraCardInfo[]
  handoffs: HandoffInfo[]
  gaps: ClipGap[]
  expansions: ExpansionRequestInfo[]
  stats: {
    card_count: number
    same_name_cards: number
    clip_count: number
    handoff_draft: number
    handoff_issued: number
    handoff_received: number
    open_gaps: number
    open_expansions: number
  }
}

export interface ClipSecondRow {
  second: number
  text: string
  mapping: { status: string; take_id: number | null; take_code: string | null; note: string } | null
  approved: boolean
  delivered: boolean
  gap: { id: number; detail: string } | null
}

export interface ClipSecondsWindow {
  clip: CardClipInfo
  recipient_id: number | null
  window_start: number
  window_end: number
  approved_ranges: [number, number][]
  delivered_ranges: [number, number][]
  seconds: ClipSecondRow[]
}

export interface PackageSecondRow {
  pkg_second: number
  source_card_code: string
  source_machine: string
  source_clip_code: string
  source_second: number
  selected: boolean
  text: string
  handoff_clip_id: number
}

export interface HandoffSecondsWindow {
  handoff_id: number
  handoff_no: string
  status: string
  total_seconds: number
  window_start: number
  window_end: number
  seconds: PackageSecondRow[]
}

export interface HandoffDemoReport {
  title: string
  all_checkpoints_passed: boolean
  checkpoints: Checkpoint[]
  payload_compare: {
    whole_card_seconds: number
    clip_package_seconds: number
    selection_count: number
    selection_each_seconds: number
    margin_seconds: number
    note: string
  }
  stats: HandoffBoard['stats']
}
