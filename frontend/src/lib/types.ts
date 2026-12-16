/** Response shapes of the UniShield 360 API (see the backend's Pydantic schemas). */

import type { Role } from "@/lib/api";

export type Gender = "male" | "female";
export type EnrollmentType = "theory" | "lab" | "both";
export type CourseType = "theory" | "lab" | "combined";
export type GenderAllocation = "male" | "female" | "mixed";
export type SessionType = "theory" | "lab";
export type SessionStatus = "pending" | "completed";
export type AttendanceStatus = "present" | "absent" | "leave" | "unmarked";
export type ViolationType = "uniform" | "proximity";
export type ViolationStatus = "pending" | "confirmed" | "dismissed";
export type Eligibility = "Eligible" | "At Risk" | "Not Eligible";

export type User = {
  id: number;
  name: string;
  role: Role;
  gender: Gender | null;
  email: string | null;
  student_roll_no: string | null;
  department: string | null;
  semester: string | null;
  section: string | null;
  is_active: boolean;
  can_sign_in: boolean;
  last_login_at: string | null;
  created_at: string;
  /** Only on course-roster responses. */
  enrollment_type?: EnrollmentType | null;
};

export type ScheduleSlot = { day_of_week: string; start_time: string; end_time: string };

export type Course = {
  id: number;
  course_code: string;
  name: string;
  type: CourseType;
  gender_allocation: GenderAllocation;
  total_credit_hours: number;
  theory_credit_hours: number;
  lab_credit_hours: number;
  theory_weekly_hours: number;
  lab_weekly_hours: number;
  semester_weeks: number;
  semester_name: string | null;
  start_date: string | null;
  instructor: string | null;
  theory_schedule: ScheduleSlot[];
  lab_schedule: ScheduleSlot[];
};

export type ClassSession = {
  id: number;
  course_id: number;
  date: string;
  start_time: string;
  end_time: string;
  session_type: SessionType;
  status: SessionStatus;
};

export type AttendanceRecord = {
  id: number;
  status: AttendanceStatus;
  student: User;
};

export type CourseAttendanceSummary = {
  /** English display label; build a translated one with `courseSummaryLabel`. */
  course: string;
  course_name: string;
  /** The theory or lab part of a combined course; null for the whole course. */
  component: "theory" | "lab" | null;
  course_code: string;
  /** Null when no instructor is assigned. */
  instructor: string | null;
  total_conducted: number;
  attended: number;
  absent: number;
  percentage: number;
  eligibility: Eligibility;
  pending_sessions: number;
};

export type StudentSummary = {
  student: { id: number; name: string; roll_no: string | null };
  courses: CourseAttendanceSummary[];
};

export type Violation = {
  id: number;
  timestamp: string;
  type: ViolationType;
  camera_id: string;
  snapshot_path: string | null;
  snapshot_url: string | null;
  confidence_score: number | null;
  status: ViolationStatus;
  details: string | null;
  /** What happened, as data, so it can be described in the reader's language (newer events). */
  facts: EventFacts | null;
  reviewed_by_id: number | null;
  reviewed_at: string | null;
  /** Short video of the seconds around the event (requires a monitoring role). */
  clip_path: string | null;
  clip_url: string | null;
  /** How many times the same people raised it; repeats are merged into one event. */
  occurrences: number;
  /** When it was last seen again (null while it happened once). */
  last_seen_at: string | null;
  /** When the retention policy deleted its snapshot, close-ups and clip. */
  evidence_deleted_at: string | null;
};

export type EventPerson = {
  role: "man" | "woman";
  /** Track number shown next to the person on the live video. */
  track: number;
  crop: string | null;
  /** Close-up of the person (requires a monitoring role). */
  crop_url: string | null;
};

export type EventFacts = {
  rule: "mixing" | "uniform";
  /** Estimated distance between the man and the woman, in metres (mixing). */
  distance_m: number | null;
  /** How long they had stayed that close, in seconds (mixing). */
  seconds: number | null;
  /** Both moved the same way while close: walking together (mixing). */
  together: boolean | null;
  people: EventPerson[];
};

export type ViolationSummary = {
  since: string;
  pending: number;
  total: number;
  by_type: Record<ViolationType, number>;
  by_status: Record<ViolationStatus, number>;
};

export type ComponentHealth = {
  status: "ok" | "degraded" | "down" | "disabled";
  detail: string | null;
};

export type Readiness = {
  status: "ok" | "degraded" | "down";
  version: string;
  components: Record<string, ComponentHealth>;
};

/** Live performance of one camera (`/api/v1/cameras/{id}/status`). */
export type LiveVideoStatus = {
  enabled: boolean;
  running: boolean;
  camera_id: string | null;
  camera_connected: boolean;
  model_loaded: boolean;
  /** Inference engine and device, e.g. "openvino · GPU (Intel Iris Xe Graphics)". Not translated. */
  engine: string | null;
  /** Annotated frames shown per second. */
  fps: number;
  /** Frames delivered by the camera per second. */
  capture_fps: number;
  /** Detector time per frame, in milliseconds. */
  inference_ms: number;
  /** Camera frame to annotated frame on screen, in milliseconds. */
  latency_ms: number;
  frames_processed: number;
  /** Camera frames skipped because a newer one was ready. */
  frames_dropped: number;
  /** Detection model, e.g. "YOLOX-tiny" or "3 policy classes". Not translated. */
  detector: string | null;
  /** Person recogniser and device, e.g. "SigLIP · openvino · GPU"; null when the
   * detection model itself tells men, women and uniforms apart. Not translated. */
  recognizer: string | null;
  /** Who tells men, women and uniforms apart. */
  recognition: "recogniser" | "detector" | "off";
  /** Recogniser time per person, in milliseconds. */
  recognition_ms: number;
  /** People tracked in the latest frame. */
  people: number;
  error: string | null;
};

export type CameraKind = "webcam" | "stream" | "file";

/** watch: only people standing in watch zones are checked; ignore: never checked here. */
export type ZoneKind = "watch" | "ignore";

export type Zone = {
  name: string;
  kind: ZoneKind;
  /** Corners as [x, y] fractions (0–1) of the picture's width and height. */
  points: [number, number][];
};

/** live: delivering frames; connecting: starting or reconnecting; offline: unreachable;
 * stopped: enabled but not running; disabled: switched off (or video is off on the server). */
export type CameraState = "live" | "connecting" | "offline" | "stopped" | "disabled";

export type Camera = {
  id: number;
  /** Short stable id used on events and evidence, e.g. "main-gate". */
  key: string;
  name: string;
  location: string | null;
  kind: CameraKind;
  /** Webcam index, stream URL or file path; passwords come back as "***". */
  source: string;
  enabled: boolean;
  mirror: boolean;
  /** Horizontal field of view of the lens, in degrees. */
  hfov_deg: number;
  mixing_enabled: boolean;
  uniform_enabled: boolean;
  /** A man and a woman closer than this, in metres, are a mixing event. */
  mixing_distance_m: number;
  /** Site calibration: every estimated distance is multiplied by this. */
  distance_scale: number;
  zones: Zone[];
  created_at: string;
  updated_at: string;
  live: {
    state: CameraState;
    fps: number;
    latency_ms: number;
    people: number;
    error: string | null;
  };
};

export type AuditAction =
  | "signed_in"
  | "signed_out"
  | "password_changed"
  | "session_revoked"
  | "profile_updated"
  | "user_created"
  | "user_updated"
  | "role_changed"
  | "user_deactivated"
  | "user_reactivated"
  | "password_reset"
  | "camera_created"
  | "camera_updated"
  | "camera_deleted"
  | "policy_updated";

/** How strictly a man's clothing must match the uniform description. */
export type Strictness = "relaxed" | "balanced" | "strict" | "custom";

/** The detection rules every camera applies (GET /api/v1/policy). */
/** Disk space taken by evidence, and the latest retention clean-up. */
export type EvidenceStatus = {
  files: number;
  bytes: number;
  free_bytes: number | null;
  total_bytes: number | null;
  /** Whether this server can write clips (its video encoder supports WebM). */
  clips_available: boolean;
  /** Clips are paused because the disk is nearly full (snapshots go on). */
  clips_paused: boolean;
  last_cleanup_at: string | null;
  last_cleanup_events: number;
  last_cleanup_files: number;
};

export type SitePolicy = {
  uniform_enabled: boolean;
  /** What men wear on top, in plain English words, e.g. "white shirt". */
  uniform_top: string;
  /** Trousers allowed with it (any one of them). */
  uniform_bottoms: string[];
  uniform_strictness: Strictness;
  uniform_threshold: number;
  /** How events put it, e.g. "white shirt with black or grey trousers". */
  uniform_description: string;
  mixing_enabled: boolean;
  /** Seconds a man and a woman must stay within the distance before an event. */
  mixing_min_seconds: number;
  /** Whether events get a short clip of the seconds around them. */
  clips_enabled: boolean;
  /** Minutes within which an event about the same people counts as a repeat (0: off). */
  merge_minutes: number;
  /** Days the evidence of pending and confirmed events is kept. */
  retention_days: number;
  /** Days the evidence of a dismissed event is kept after the decision. */
  dismissed_retention_days: number;
  evidence: EvidenceStatus;
  /** Whether new words can be used (the optional text encoder is installed). */
  rewording_available: boolean;
  default_top: string;
  default_bottoms: string[];
  updated_at: string | null;
  updated_by_name: string | null;
};

/** One person in a uniform preview, judged from a single look. */
export type PreviewPerson = {
  track: number;
  /** x1, y1, x2, y2 as fractions of the picture's width and height. */
  box: [number, number, number, number];
  gender: "man" | "woman" | "unsure";
  /** For men only; "not_judged" when too far away or cut off by the frame. */
  uniform: "uniform" | "no_uniform" | "not_judged" | null;
  margin: number | null;
};

export type UniformPreview = {
  camera_id: number;
  /** data:image/jpeg;base64,… */
  image: string;
  width: number;
  height: number;
  uniform_description: string;
  uniform_threshold: number;
  people: PreviewPerson[];
};

export type AuditEvent = {
  id: number;
  created_at: string;
  action: AuditAction;
  actor_id: number | null;
  actor_name: string | null;
  target_id: number | null;
  target_name: string | null;
  /** Changed fields as `{field: [old, new]}`, or other context such as `source`. */
  details: Record<string, unknown> | null;
  ip_address: string | null;
};

export type SignedInSession = {
  id: string;
  signed_in_at: string;
  last_active_at: string;
  expires_at: string;
  user_agent: string | null;
  ip_address: string | null;
  current: boolean;
};
