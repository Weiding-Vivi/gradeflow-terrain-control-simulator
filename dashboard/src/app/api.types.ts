export interface TerrainPoint {
  position: number;
  elevation: number;
}

export interface TerrainResponse {
  points: TerrainPoint[];
}

export interface DiagnosticEvent {
  timestamp_seconds: number | null;
  last_timestamp_seconds?: number | null;
  component: string;
  severity: string;
  fault_code: string;
  message: string;
  repeat_count?: number;
}

export interface Evaluation {
  target_elevation: number | null;
  signed_grade_error: number | null;
  absolute_grade_error: number | null;
  grade_status: string;
  guidance: string;
  reason: string;
}

export interface Reading {
  position: number | null;
  blade_elevation: number | null;
  tolerance: number | null;
  timestamp_seconds: number | null;
  sensor_status: string;
}

export interface SimulationState {
  reading: Reading;
  evaluation: Evaluation;
  diagnostics: DiagnosticEvent[];
}

export interface StatusResponse {
  running: boolean;
  mode: 'manual' | 'automatic';
  fault: string;
  step_index: number;
  latest_state: SimulationState | null;
}

export interface StartResponse {
  status: StatusResponse;
  state: SimulationState;
}

export interface DiagnosticsResponse {
  events: DiagnosticEvent[];
}
