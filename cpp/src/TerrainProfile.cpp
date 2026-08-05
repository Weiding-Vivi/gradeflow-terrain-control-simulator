#include "gradeflow/TerrainProfile.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>

namespace gradeflow {

namespace {

bool finitePoint(const TerrainPoint& point) {
  return std::isfinite(point.position) && std::isfinite(point.elevation);
}

}  // namespace

TerrainProfile::TerrainProfile(std::vector<TerrainPoint> points)
    : points_(std::move(points)) {
  if (points_.size() < 2) {
    throw std::invalid_argument("terrain profile requires at least two points");
  }

  for (std::size_t index = 0; index < points_.size(); ++index) {
    if (!finitePoint(points_[index])) {
      throw std::invalid_argument("terrain profile points must be finite");
    }

    if (index > 0 && points_[index].position <= points_[index - 1].position) {
      throw std::invalid_argument(
          "terrain profile positions must be strictly increasing");
    }
  }
}

std::optional<double> TerrainProfile::targetElevationAt(double position) const {
  if (!std::isfinite(position) || !contains(position)) {
    return std::nullopt;
  }

  const auto upper = std::lower_bound(
      points_.begin(), points_.end(), position,
      [](const TerrainPoint& point, double value) {
        return point.position < value;
      });
  if (upper != points_.end() && upper->position == position) {
    return upper->elevation;
  }

  const auto lower = upper - 1;
  const double span = upper->position - lower->position;
  const double fraction = (position - lower->position) / span;
  return lower->elevation + fraction * (upper->elevation - lower->elevation);
}

bool TerrainProfile::contains(double position) const {
  return std::isfinite(position) && position >= points_.front().position &&
         position <= points_.back().position;
}

const std::vector<TerrainPoint>& TerrainProfile::points() const {
  return points_;
}

}  // namespace gradeflow
