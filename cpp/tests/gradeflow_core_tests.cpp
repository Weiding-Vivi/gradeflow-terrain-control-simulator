#include "gradeflow/GradeController.hpp"

#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace {

constexpr double kEpsilon = 1e-9;

gradeflow::TerrainProfile testProfile() {
  return gradeflow::TerrainProfile({
      {0.0, 100.0},
      {10.0, 110.0},
      {20.0, 90.0},
  });
}

gradeflow::GradeController testController() {
  return gradeflow::GradeController(testProfile());
}

gradeflow::MachineReading readingAt(double position, double blade_elevation) {
  return {position, blade_elevation, 0.25, 100.0,
          gradeflow::SensorStatus::Healthy};
}

gradeflow::EvaluationClock freshClock() {
  return {101.0, 5.0};
}

void require(bool condition, const std::string& message) {
  if (!condition) {
    throw std::runtime_error(message);
  }
}

void requireNear(double actual, double expected, const std::string& message) {
  require(std::abs(actual - expected) <= kEpsilon,
          message + ": expected " + std::to_string(expected) + ", got " +
              std::to_string(actual));
}

void requireFault(const gradeflow::GradeEvaluation& evaluation,
                  gradeflow::FaultCode expected_code,
                  const std::string& message) {
  require(evaluation.guidance == gradeflow::Guidance::SafeStop,
          message + " should safe stop");
  require(evaluation.grade_status == gradeflow::GradeStatus::Invalid,
          message + " should be invalid");
  require(evaluation.diagnostics.size() == 1,
          message + " should emit one diagnostic event");
  require(evaluation.diagnostics[0].component == "grade_control_core",
          message + " diagnostic component");
  require(evaluation.diagnostics[0].severity == gradeflow::DiagnosticSeverity::Error,
          message + " diagnostic severity");
  require(evaluation.diagnostics[0].fault_code == expected_code,
          message + " diagnostic fault code");
  require(!evaluation.diagnostics[0].message.empty(),
          message + " diagnostic message");
}

void exactTerrainPointLookup() {
  const auto target = testProfile().targetElevationAt(10.0);
  require(target.has_value(), "exact terrain lookup should return a value");
  requireNear(*target, 110.0, "exact terrain lookup");
}

void interpolationBetweenTwoPoints() {
  const auto target = testProfile().targetElevationAt(5.0);
  require(target.has_value(), "interpolation should return a value");
  requireNear(*target, 105.0, "interpolated elevation");
}

void terrainBoundaryLookup() {
  const auto profile = testProfile();
  const auto first = profile.targetElevationAt(0.0);
  const auto last = profile.targetElevationAt(20.0);
  require(first.has_value(), "first boundary should return a value");
  require(last.has_value(), "last boundary should return a value");
  requireNear(*first, 100.0, "first boundary elevation");
  requireNear(*last, 90.0, "last boundary elevation");
}

void malformedTerrainConstruction() {
  bool duplicate_rejected = false;
  try {
    gradeflow::TerrainProfile duplicate_positions({
        {0.0, 100.0},
        {0.0, 101.0},
    });
  } catch (const std::invalid_argument&) {
    duplicate_rejected = true;
  }
  require(duplicate_rejected, "duplicate terrain positions should be rejected");

  bool non_finite_rejected = false;
  try {
    gradeflow::TerrainProfile non_finite({
        {0.0, 100.0},
        {10.0, std::numeric_limits<double>::infinity()},
    });
  } catch (const std::invalid_argument&) {
    non_finite_rejected = true;
  }
  require(non_finite_rejected, "non-finite terrain point should be rejected");
}

void positionOutsideTerrainRange() {
  const auto evaluation =
      testController().evaluate(readingAt(25.0, 90.0), freshClock());
  requireFault(evaluation, gradeflow::FaultCode::PositionOutsideProfile,
               "outside profile");
  require(!evaluation.target_elevation.has_value(),
          "outside profile should not provide a target");
}

void raiseDecision() {
  const auto evaluation =
      testController().evaluate(readingAt(5.0, 104.0), freshClock());
  require(evaluation.guidance == gradeflow::Guidance::Raise,
          "blade below target should raise");
  require(evaluation.grade_status == gradeflow::GradeStatus::Fill,
          "blade below target should be fill status");
  requireNear(*evaluation.signed_grade_error, -1.0, "raise signed error");
}

void lowerDecision() {
  const auto evaluation =
      testController().evaluate(readingAt(5.0, 106.0), freshClock());
  require(evaluation.guidance == gradeflow::Guidance::Lower,
          "blade above target should lower");
  require(evaluation.grade_status == gradeflow::GradeStatus::Cut,
          "blade above target should be cut status");
  requireNear(*evaluation.signed_grade_error, 1.0, "lower signed error");
}

void holdDecision() {
  const auto evaluation =
      testController().evaluate(readingAt(5.0, 105.1), freshClock());
  require(evaluation.guidance == gradeflow::Guidance::Hold,
          "blade within tolerance should hold");
  require(evaluation.grade_status == gradeflow::GradeStatus::OnGrade,
          "blade within tolerance should be on grade");
}

void exactToleranceBoundary() {
  auto reading = readingAt(5.0, 105.25);
  reading.tolerance = 0.25;
  const auto evaluation = testController().evaluate(reading, freshClock());
  require(evaluation.guidance == gradeflow::Guidance::Hold,
          "exact tolerance boundary should hold");
  require(evaluation.grade_status == gradeflow::GradeStatus::OnGrade,
          "exact tolerance boundary should be on grade");
}

void unhealthySensor() {
  auto reading = readingAt(5.0, 105.0);
  reading.sensor_status = gradeflow::SensorStatus::Unhealthy;
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::SensorUnavailable,
               "unhealthy sensor");
}

void staleReading() {
  auto reading = readingAt(5.0, 105.0);
  reading.timestamp_seconds = 90.0;
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::StaleReading, "stale reading");
}

void futureReading() {
  auto reading = readingAt(5.0, 105.0);
  reading.timestamp_seconds = 102.0;
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::FutureReading, "future reading");
}

void invalidNumericInput() {
  auto reading = readingAt(5.0, 105.0);
  reading.blade_elevation = std::numeric_limits<double>::quiet_NaN();
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::NonFiniteInput,
               "invalid numeric input");
}

void invalidTolerance() {
  auto reading = readingAt(5.0, 105.0);
  reading.tolerance = 0.0;
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::InvalidTolerance,
               "zero tolerance");
}

void unrealisticElevationJump() {
  auto reading = readingAt(5.0, 130.0);
  reading.previous_blade_elevation = 105.0;
  reading.max_blade_elevation_change = 5.0;
  const auto evaluation = testController().evaluate(reading, freshClock());
  requireFault(evaluation, gradeflow::FaultCode::UnrealisticElevationJump,
               "unrealistic elevation jump");
}

void healthyReadingHasNoDiagnostics() {
  const auto evaluation =
      testController().evaluate(readingAt(5.0, 105.0), freshClock());
  require(evaluation.guidance == gradeflow::Guidance::Hold,
          "healthy reading should hold");
  require(evaluation.diagnostics.empty(), "healthy reading has no diagnostics");
}

void deterministicRepeatedEvaluation() {
  const auto controller = testController();
  const auto reading = readingAt(7.5, 107.0);
  const auto clock = freshClock();

  const auto first = controller.evaluate(reading, clock);
  for (int index = 0; index < 10; ++index) {
    const auto next = controller.evaluate(reading, clock);
    require(first.target_elevation == next.target_elevation,
            "target elevation should be deterministic");
    require(first.signed_grade_error == next.signed_grade_error,
            "signed error should be deterministic");
    require(first.absolute_grade_error == next.absolute_grade_error,
            "absolute error should be deterministic");
    require(first.grade_status == next.grade_status,
            "grade status should be deterministic");
    require(first.guidance == next.guidance,
            "guidance should be deterministic");
  }
}

}  // namespace

int main() {
  try {
    exactTerrainPointLookup();
    interpolationBetweenTwoPoints();
    terrainBoundaryLookup();
    malformedTerrainConstruction();
    positionOutsideTerrainRange();
    raiseDecision();
    lowerDecision();
    holdDecision();
    exactToleranceBoundary();
    unhealthySensor();
    staleReading();
    futureReading();
    invalidNumericInput();
    invalidTolerance();
    unrealisticElevationJump();
    healthyReadingHasNoDiagnostics();
    deterministicRepeatedEvaluation();
  } catch (const std::exception& error) {
    std::cerr << "Test failed: " << error.what() << '\n';
    return 1;
  }

  std::cout << "All gradeflow core tests passed\n";
  return 0;
}
