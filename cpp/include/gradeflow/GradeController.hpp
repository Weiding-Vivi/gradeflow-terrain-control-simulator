#pragma once

#include "gradeflow/TerrainProfile.hpp"

#include <optional>
#include <string>
#include <vector>

namespace gradeflow {

enum class SensorStatus {
  Healthy,
  Unhealthy
};

enum class GradeStatus {
  Cut,
  Fill,
  OnGrade,
  Invalid
};

enum class Guidance {
  Raise,
  Lower,
  Hold,
  SafeStop
};

enum class DiagnosticSeverity {
  Info,
  Warning,
  Error
};

enum class FaultCode {
  None,
  NonFiniteInput,
  InvalidTolerance,
  SensorUnavailable,
  StaleReading,
  FutureReading,
  PositionOutsideProfile,
  UnrealisticElevationJump
};

struct MachineReading {
  double position = 0.0;
  double blade_elevation = 0.0;
  double tolerance = 0.0;
  double timestamp_seconds = 0.0;
  SensorStatus sensor_status = SensorStatus::Healthy;
  std::optional<double> previous_blade_elevation;
  std::optional<double> max_blade_elevation_change;
};

struct EvaluationClock {
  double current_time_seconds = 0.0;
  double stale_after_seconds = 0.0;
};

struct DiagnosticEvent {
  double timestamp_seconds = 0.0;
  std::string component;
  DiagnosticSeverity severity = DiagnosticSeverity::Error;
  FaultCode fault_code = FaultCode::None;
  std::string message;
};

struct GradeEvaluation {
  std::optional<double> target_elevation;
  std::optional<double> signed_grade_error;
  std::optional<double> absolute_grade_error;
  GradeStatus grade_status = GradeStatus::Invalid;
  Guidance guidance = Guidance::SafeStop;
  std::string reason;
  std::vector<DiagnosticEvent> diagnostics;
};

// Sign convention:
// signed_grade_error = actual blade elevation - target elevation.
// Positive error means the blade is above target and should lower.
// Negative error means the blade is below target and should raise.
// Errors within tolerance hold. Invalid readings produce SafeStop.
class GradeController {
 public:
  explicit GradeController(TerrainProfile terrain_profile);

  GradeEvaluation evaluate(const MachineReading& reading,
                           const EvaluationClock& clock) const;

 private:
  TerrainProfile terrain_profile_;
};

const char* to_string(SensorStatus status);
const char* to_string(GradeStatus status);
const char* to_string(Guidance guidance);
const char* to_string(DiagnosticSeverity severity);
const char* to_string(FaultCode fault_code);

}  // namespace gradeflow
