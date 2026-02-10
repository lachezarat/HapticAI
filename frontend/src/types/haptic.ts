export type SceneType = 'action' | 'dialogue' | 'ambient' | 'transition';
export type EffectType = 'impact' | 'sway' | 'vibration' | 'freefall' | 'acceleration';
export type ScentType = 'none' | 'forest' | 'ocean' | 'smoke' | 'flowers';
export type PipelineStage =
  | 'uploading'
  | 'extracting_audio'
  | 'splitting_video'
  | 'analyzing_narrative'
  | 'generating_haptics'
  | 'aligning_audio'
  | 'complete'
  | 'error';

export interface SceneSegment {
  start_ms: number;
  end_ms: number;
  scene_type: SceneType;
  intensity: number;
  description: string;
}

export interface MotionVector {
  pitch: number;
  yaw: number;
  heave: number;
}

export interface EnvironmentEffects {
  wind: number;
  water: number;
  fog: number;
  strobe: number;
  scent: ScentType;
}

export interface HapticEvent {
  timestamp_ms: number;
  duration_ms: number;
  effect_type: EffectType;
  motion: MotionVector;
  environment: EnvironmentEffects;
  intensity: number;
  reasoning: string;
}

export interface TimelineMetadata {
  video_duration_ms: number;
  total_events: number;
  scene_segments: SceneSegment[];
  narrative_summary: string;
  processing_time_sec: number;
  pro_model: string;
  video_fps: number;
  total_segments: number;
}

export interface HapticTimeline {
  events: HapticEvent[];
  metadata: TimelineMetadata;
}

export interface LogEntry {
  timestamp: number;
  level: 'info' | 'success' | 'warning' | 'error';
  message: string;
}

export interface PipelineStatus {
  stage: PipelineStage;
  progress: number;
  message: string;
  error: string | null;
  log_entries: LogEntry[];
}

export interface UploadResponse {
  job_id: string;
  filename: string;
  size_mb: number;
}

export interface HapticState {
  pitch: number;
  yaw: number;
  heave: number;
  vibration: number;
  wind: number;
  water: number;
  fog: number;
  strobe: number;
  scent: ScentType;
  intensity: number;
}

export interface AiEditResponse {
  summary: string;
  events_modified: number;
  events_added: number;
  events_removed: number;
  total_events: number;
  events: HapticEvent[];
}

export interface JobSummary {
  job_id: string;
  video_filename: string;
  created_at: string;
  event_count: number;
  video_duration_ms: number;
}

export const HAPTIC_REST: HapticState = {
  pitch: 0,
  yaw: 0,
  heave: 0,
  vibration: 0,
  wind: 0,
  water: 0,
  fog: 0,
  strobe: 0,
  scent: 'none',
  intensity: 0,
};
