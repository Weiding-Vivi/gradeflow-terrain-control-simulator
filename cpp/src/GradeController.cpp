#include "gradeflow/GradeController.hpp"

#include <cmath>
#include <utility>

namespace gradeflow {

namespace {

bool finite(double value) {
  return std::isfinite(value);
}

GradeEvaluation safeStop(double timestamp_seconds,
                         FaultCode fault_code,
                         std::string reason) {
  GradeEvaluation evaluation;
  evaluation.reason = std::move(reason);
  evaluation.diagnostics.push_back({
      timestamp_seconds,
      "grade_control_core",
      DiagnosticSeverity::Error,
      fault_code,
      evaluation.reason,
  });
  return evaluation;
}

}  // namespace

GradeController::GradeController(TerrainProfile terrain_profile)
    : terrain_profile_(std::move(terrain_profile)) {}

GradeEvaluation GradeController::evaluate(const MachineReading& reading,
                                          const EvaluationClock& clock) const {
  if (!finite(reading.position) || !finite(reading.blade_elevation) ||
      !finite(reading.tolerance) || !finite(reading.timestamp_seconds) ||
      !finite(clock.current_time_seconds) || !finite(clock.stale_after_seconds)) {
    return safeStop(reading.timestamp_seconds, FaultCode::NonFiniteInput,
                    "numeric input is not finite");
  }

  if ((reading.previous_blade_elevation.has_value() &&
       !finite(*reading.previous_blade_elevation)) ||
      (reading.max_blade_elevation_change.has_value() &&
       !finite(*reading.max_blade_elevation_change))) {
    return safeStop(reading.timestamp_seconds, FaultCode::NonFiniteInput,
                    "numeric input is not finite");
  }

  if (reading.tolerance <= 0.0) {
    return safeStop(reading.timestamp_seconds, FaultCode::InvalidTolerance,
                    "tolerance must be positive");
  }

  if (reading.max_blade_elevation_change.has_value() &&
      *reading.max_blade_elevation_change <= 0.0) {
    return safeStop(reading.timestamp_seconds, FaultCode::InvalidTolerance,
                    "maximum blade elevation change must be positive");
  }

  if (reading.sensor_status != SensorStatus::Healthy) {
    return safeStop(reading.timestamp_seconds, FaultCode::SensorUnavailable,
                    "sensor status is not healthy");
  }

  if (clock.stale_after_seconds < 0.0 ||
      clock.current_time_seconds - reading.timestamp_seconds >
          clock.stale_after_seconds) {
    return safeStop(reading.timestamp_seconds, FaultCode::StaleReading,
                    "reading is stale");
  }

  if (reading.timestamp_seconds > clock.current_time_seconds) {
    return safeStop(reading.timestamp_seconds, FaultCode::FutureReading,
                    "reading timestamp is in the future");
  }

  if (reading.previous_blade_elevation.has_value() &&
      reading.max_blade_elevation_change.has_value() &&
      std::abs(reading.blade_elevation - *reading.previous_blade_elevation) >
          *reading.max_blade_elevation_change) {
    return safeStop(reading.timestamp_seconds,
                    FaultCode::UnrealisticElevationJump,
                    "blade elevation changed unrealistically");
  }

  const std::optional<double> target_elevation =
      terrain_profile_.targetElevationAt(reading.position);
  if (!target_elevation.has_value()) {
    return safeStop(reading.timestamp_seconds, FaultCode::PositionOutsideProfile,
                    "position is outside supported terrain profile");
  }

  const double signed_error = reading.blade_elevation - *target_elevation;
  const double absolute_error = std::abs(signed_error);

  GradeEvaluation evaluation;
  evaluation.target_elevation = target_elevation;
  evaluation.signed_grade_error = signed_error;
  evaluation.absolute_grade_error = absolute_error;

  if (absolute_error <= reading.tolerance) {
    evaluation.grade_status = GradeStatus::OnGrade;
    evaluation.guidance = Guidance::Hold;
    evaluation.reason = "within tolerance";
  } else if (signed_error > 0.0) {
    evaluation.grade_status = GradeStatus::Cut;
    evaluation.guidance = Guidance::Lower;
    evaluation.reason = "blade is above target";
  } else {
    evaluation.grade_status = GradeStatus::Fill;
    evaluation.guidance = Guidance::Raise;
    evaluation.reason = "blade is below target";
  }

  return evaluation;
}

const char* to_string(SensorStatus status) {
  switch (status) {
    case SensorStatus::Healthy:
      return "HEALTHY";
    case SensorStatus::Unhealthy:
      return "UNHEALTHY";
  }
  return "UNKNOWN";
}

const char* to_string(GradeStatus status) {
  switch (status) {
    case GradeStatus::Cut:
      return "CUT";
    case GradeStatus::Fill:
      return "FILL";
    case GradeStatus::OnGrade:
      return "ON_GRADE";
    case GradeStatus::Invalid:
      return "INVALID";
  }
  return "UNKNOWN";
}

const char* to_string(Guidance guidance) {
  switch (guidance) {
    case Guidance::Raise:
      return "RAISE";
    case Guidance::Lower:
      return "LOWER";
    case Guidance::Hold:
      return "HOLD";
    case Guidance::SafeStop:
      return "SAFE_STOP";
  }
  return "UNKNOWN";
}

const char* to_string(DiagnosticSeverity severity) {
  switch (severity) {
    case DiagnosticSeverity::Info:
      return "INFO";
    case DiagnosticSeverity::Warning:
      return "WARNING";
    case DiagnosticSeverity::Error:
      return "ERROR";
  }
  return "UNKNOWN";
}

const char* to_string(FaultCode fault_code) {
  switch (fault_code) {
    case FaultCode::None:
      return "NONE";
    case FaultCode::NonFiniteInput:
      return "NON_FINITE_INPUT";
    case FaultCode::InvalidTolerance:
      return "INVALID_TOLERANCE";
    case FaultCode::SensorUnavailable:
      return "SENSOR_UNAVAILABLE";
    case FaultCode::StaleReading:
      return "STALE_READING";
    case FaultCode::FutureReading:
      return "FUTURE_READING";
    case FaultCode::PositionOutsideProfile:
      return "POSITION_OUTSIDE_PROFILE";
    case FaultCode::UnrealisticElevationJump:
      return "UNREALISTIC_ELEVATION_JUMP";
  }
  return "UNKNOWN";
}

}  // namespace gradeflow
