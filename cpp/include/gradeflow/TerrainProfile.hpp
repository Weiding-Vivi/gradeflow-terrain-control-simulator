#pragma once

#include <optional>
#include <vector>

namespace gradeflow {

struct TerrainPoint {
  double position = 0.0;
  double elevation = 0.0;
};

// Stores a one-dimensional terrain profile as strictly increasing
// position/elevation points and provides linear interpolation.
class TerrainProfile {
 public:
  explicit TerrainProfile(std::vector<TerrainPoint> points);

  std::optional<double> targetElevationAt(double position) const;
  bool contains(double position) const;

  const std::vector<TerrainPoint>& points() const;

 private:
  std::vector<TerrainPoint> points_;
};

}  // namespace gradeflow
