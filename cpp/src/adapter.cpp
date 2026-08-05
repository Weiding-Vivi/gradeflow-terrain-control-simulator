#include "gradeflow/GradeController.hpp"

#include <cmath>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <iomanip>
#include <map>
#include <optional>
#include <ostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

std::string jsonEscape(const std::string& value) {
  std::ostringstream escaped;
  for (const unsigned char character : value) {
    switch (character) {
      case '"':
        escaped << "\\\"";
        break;
      case '\\':
        escaped << "\\\\";
        break;
      case '\b':
        escaped << "\\b";
        break;
      case '\f':
        escaped << "\\f";
        break;
      case '\n':
        escaped << "\\n";
        break;
      case '\r':
        escaped << "\\r";
        break;
      case '\t':
        escaped << "\\t";
        break;
      default:
        if (character < 0x20) {
          escaped << "\\u" << std::hex << std::setw(4) << std::setfill('0')
                  << static_cast<int>(character) << std::dec;
        } else {
          escaped << character;
        }
        break;
    }
  }
  return escaped.str();
}

double parseDouble(const std::string& value, const std::string& field_name) {
  char* end = nullptr;
  const double parsed = std::strtod(value.c_str(), &end);
  if (end == value.c_str() || *end != '\0') {
    throw std::invalid_argument("invalid numeric value for " + field_name);
  }
  return parsed;
}

std::vector<gradeflow::TerrainPoint> parseTerrain(const std::string& raw) {
  std::vector<gradeflow::TerrainPoint> points;
  std::stringstream terrain_stream(raw);
  std::string raw_point;

  while (std::getline(terrain_stream, raw_point, ',')) {
    const std::size_t separator = raw_point.find(':');
    if (separator == std::string::npos) {
      throw std::invalid_argument("terrain points must use position:elevation");
    }

    points.push_back({
        parseDouble(raw_point.substr(0, separator), "terrain position"),
        parseDouble(raw_point.substr(separator + 1), "terrain elevation"),
    });
  }

  return points;
}

gradeflow::SensorStatus parseSensorStatus(const std::string& value) {
  if (value == "HEALTHY") {
    return gradeflow::SensorStatus::Healthy;
  }
  if (value == "UNHEALTHY") {
    return gradeflow::SensorStatus::Unhealthy;
  }
  throw std::invalid_argument("sensor_status must be HEALTHY or UNHEALTHY");
}

void printOptionalNumber(const std::optional<double>& value) {
  if (value.has_value() && std::isfinite(*value)) {
    std::cout << *value;
  } else {
    std::cout << "null";
  }
}

void printJsonNumber(double value) {
  if (std::isfinite(value)) {
    std::cout << value;
  } else {
    std::cout << "null";
  }
}

void printEvaluationJson(const gradeflow::MachineReading& reading,
                         const gradeflow::EvaluationClock& clock,
                         const gradeflow::GradeEvaluation& evaluation) {
  std::cout << "{";
  std::cout << "\"reading\":{";
  std::cout << "\"position\":";
  printJsonNumber(reading.position);
  std::cout << ",\"blade_elevation\":";
  printJsonNumber(reading.blade_elevation);
  std::cout << ",\"tolerance\":";
  printJsonNumber(reading.tolerance);
  std::cout << ",\"timestamp_seconds\":";
  printJsonNumber(reading.timestamp_seconds);
  std::cout << ",";
  std::cout << "\"sensor_status\":\"" << gradeflow::to_string(reading.sensor_status)
            << "\",";
  std::cout << "\"previous_blade_elevation\":";
  printOptionalNumber(reading.previous_blade_elevation);
  std::cout << ",\"max_blade_elevation_change\":";
  printOptionalNumber(reading.max_blade_elevation_change);
  std::cout << "},";
  std::cout << "\"clock\":{";
  std::cout << "\"current_time_seconds\":";
  printJsonNumber(clock.current_time_seconds);
  std::cout << ",\"stale_after_seconds\":";
  printJsonNumber(clock.stale_after_seconds);
  std::cout << "},";
  std::cout << "\"evaluation\":{";
  std::cout << "\"target_elevation\":";
  printOptionalNumber(evaluation.target_elevation);
  std::cout << ",\"signed_grade_error\":";
  printOptionalNumber(evaluation.signed_grade_error);
  std::cout << ",\"absolute_grade_error\":";
  printOptionalNumber(evaluation.absolute_grade_error);
  std::cout << ",\"grade_status\":\"" << gradeflow::to_string(evaluation.grade_status)
            << "\",";
  std::cout << "\"guidance\":\"" << gradeflow::to_string(evaluation.guidance)
            << "\",";
  std::cout << "\"reason\":\"" << jsonEscape(evaluation.reason) << "\"";
  std::cout << "},";
  std::cout << "\"diagnostics\":[";
  for (std::size_t index = 0; index < evaluation.diagnostics.size(); ++index) {
    const auto& diagnostic = evaluation.diagnostics[index];
    if (index > 0) {
      std::cout << ",";
    }
    std::cout << "{";
    std::cout << "\"timestamp_seconds\":";
    printJsonNumber(diagnostic.timestamp_seconds);
    std::cout << ",\"component\":\"" << jsonEscape(diagnostic.component) << "\",";
    std::cout << "\"severity\":\"" << gradeflow::to_string(diagnostic.severity)
              << "\",";
    std::cout << "\"fault_code\":\"" << gradeflow::to_string(diagnostic.fault_code)
              << "\",";
    std::cout << "\"message\":\"" << jsonEscape(diagnostic.message) << "\"";
    std::cout << "}";
  }
  std::cout << "]}";
  std::cout << '\n';
}

std::map<std::string, std::string> parseArguments(int argc, char* argv[]) {
  std::map<std::string, std::string> values;

  for (int index = 1; index < argc; ++index) {
    const std::string argument = argv[index];
    if (argument == "--terrain" || argument == "--current-time" ||
        argument == "--stale-after") {
      if (index + 1 >= argc) {
        throw std::invalid_argument(argument + " requires a value");
      }
      values[argument.substr(2)] = argv[++index];
      continue;
    }

    const std::size_t separator = argument.find('=');
    if (separator == std::string::npos) {
      throw std::invalid_argument("expected key=value reading argument");
    }
    values[argument.substr(0, separator)] = argument.substr(separator + 1);
  }

  return values;
}

std::string requiredValue(const std::map<std::string, std::string>& values,
                          const std::string& key) {
  const auto found = values.find(key);
  if (found == values.end()) {
    throw std::invalid_argument("missing required argument: " + key);
  }
  return found->second;
}

std::optional<double> optionalDouble(
    const std::map<std::string, std::string>& values,
    const std::string& key) {
  const auto found = values.find(key);
  if (found == values.end()) {
    return std::nullopt;
  }
  return parseDouble(found->second, key);
}

}  // namespace

int main(int argc, char* argv[]) {
  try {
    const auto values = parseArguments(argc, argv);
    const gradeflow::TerrainProfile terrain_profile(
        parseTerrain(requiredValue(values, "terrain")));
    const gradeflow::GradeController controller(terrain_profile);

    const gradeflow::MachineReading reading{
        parseDouble(requiredValue(values, "position"), "position"),
        parseDouble(requiredValue(values, "blade_elevation"), "blade_elevation"),
        parseDouble(requiredValue(values, "tolerance"), "tolerance"),
        parseDouble(requiredValue(values, "timestamp_seconds"),
                    "timestamp_seconds"),
        parseSensorStatus(requiredValue(values, "sensor_status")),
        optionalDouble(values, "previous_blade_elevation"),
        optionalDouble(values, "max_blade_elevation_change"),
    };
    const gradeflow::EvaluationClock clock{
        parseDouble(requiredValue(values, "current-time"), "current-time"),
        parseDouble(requiredValue(values, "stale-after"), "stale-after"),
    };

    printEvaluationJson(reading, clock, controller.evaluate(reading, clock));
    return 0;
  } catch (const std::exception& error) {
    std::cerr << "gradeflow_adapter error: " << error.what() << '\n';
    return 2;
  }
}
