#include "gradeflow/GradeController.hpp"

#include <iomanip>
#include <iostream>
#include <optional>
#include <vector>

namespace {

void printOptional(const std::optional<double>& value) {
  if (value.has_value()) {
    std::cout << std::fixed << std::setprecision(2) << *value;
  } else {
    std::cout << "n/a";
  }
}

void printEvaluation(const gradeflow::MachineReading& reading,
                     const gradeflow::GradeEvaluation& evaluation) {
  std::cout << "position=" << reading.position
            << " blade=" << reading.blade_elevation << " target=";
  printOptional(evaluation.target_elevation);
  std::cout << " signed_error=";
  printOptional(evaluation.signed_grade_error);
  std::cout << " absolute_error=";
  printOptional(evaluation.absolute_grade_error);
  std::cout << " status=" << gradeflow::to_string(evaluation.grade_status)
            << " guidance=" << gradeflow::to_string(evaluation.guidance)
            << " reason=\"" << evaluation.reason << "\"\n";
}

}  // namespace

int main() {
  const gradeflow::TerrainProfile profile({
      {0.0, 100.0},
      {10.0, 101.0},
      {20.0, 99.0},
  });

  const gradeflow::GradeController controller(profile);
  const gradeflow::EvaluationClock clock{12.0, 5.0};

  const std::vector<gradeflow::MachineReading> examples = {
      {5.0, 100.10, 0.05, 10.0, gradeflow::SensorStatus::Healthy},
      {10.0, 100.50, 0.10, 11.0, gradeflow::SensorStatus::Healthy},
      {15.0, 100.02, 0.05, 11.5, gradeflow::SensorStatus::Healthy},
      {25.0, 99.00, 0.10, 12.0, gradeflow::SensorStatus::Healthy},
      {5.0, 100.50, 0.10, 0.0, gradeflow::SensorStatus::Healthy},
  };

  std::cout << "Gradeflow terrain-control core demonstration\n";
  std::cout << "Sign convention: signed_error = blade_elevation - target_elevation\n";

  for (const auto& reading : examples) {
    printEvaluation(reading, controller.evaluate(reading, clock));
  }

  return 0;
}
