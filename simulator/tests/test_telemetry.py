import math
import unittest

from gradeflow_simulator import (
    FaultScenario,
    SimulationConfig,
    SimulationMode,
    TelemetrySimulator,
    TerrainPoint,
    TerrainProfile,
)


def terrain_profile():
    return TerrainProfile(
        [
            TerrainPoint(0.0, 100.0),
            TerrainPoint(10.0, 110.0),
            TerrainPoint(20.0, 90.0),
        ]
    )


def readings_for(**overrides):
    config_values = {
        "terrain_profile": terrain_profile(),
        "mode": SimulationMode.MANUAL,
        "reading_count": 4,
        "start_position": 0.0,
        "speed_units_per_second": 5.0,
        "step_seconds": 1.0,
        "start_timestamp_seconds": 100.0,
        "tolerance": 0.25,
        "blade_offset": 0.5,
        "noise_stddev": 0.0,
        "random_seed": 7,
    }
    config_values.update(overrides)
    return TelemetrySimulator(SimulationConfig(**config_values)).generate()


class TerrainProfileTests(unittest.TestCase):
    def test_exact_lookup_and_interpolation(self):
        profile = terrain_profile()

        self.assertEqual(profile.elevation_at(10.0), 110.0)
        self.assertEqual(profile.elevation_at(5.0), 105.0)

    def test_outside_range_has_no_elevation(self):
        self.assertIsNone(terrain_profile().elevation_at(21.0))


class TelemetrySimulatorTests(unittest.TestCase):
    def test_generates_machine_moving_along_profile(self):
        readings = readings_for()

        self.assertEqual([reading.position for reading in readings], [0.0, 5.0, 10.0, 15.0])
        self.assertEqual([reading.timestamp_seconds for reading in readings], [100.0, 101.0, 102.0, 103.0])

    def test_manual_mode_applies_offset_to_target(self):
        readings = readings_for()

        self.assertEqual(readings[1].blade_elevation, 105.5)

    def test_automatic_mode_moves_blade_toward_target(self):
        readings = readings_for(
            mode=SimulationMode.AUTOMATIC,
            automatic_response=0.5,
            blade_offset=0.0,
        )

        self.assertEqual(readings[0].blade_elevation, 100.0)
        self.assertEqual(readings[1].blade_elevation, 102.5)
        self.assertEqual(readings[2].blade_elevation, 106.25)

    def test_noise_is_deterministic_with_seed(self):
        first = readings_for(noise_stddev=0.1, random_seed=123)
        second = readings_for(noise_stddev=0.1, random_seed=123)

        self.assertEqual(
            [reading.blade_elevation for reading in first],
            [reading.blade_elevation for reading in second],
        )

    def test_export_matches_cpp_machine_reading_fields(self):
        line = readings_for(reading_count=1)[0].to_cli_contract()

        self.assertEqual(
            line,
            "position=0.000000 blade_elevation=100.500000 "
            "tolerance=0.250000 timestamp_seconds=100.000000 "
            "sensor_status=HEALTHY",
        )

    def test_sensor_unavailable_fault(self):
        readings = readings_for(
            fault_scenario=FaultScenario.SENSOR_UNAVAILABLE,
            fault_step=1,
        )

        self.assertEqual(readings[1].sensor_status, "UNHEALTHY")

    def test_stale_timestamp_fault(self):
        readings = readings_for(
            fault_scenario=FaultScenario.STALE_TIMESTAMP,
            fault_step=2,
            stale_age_seconds=30.0,
        )

        self.assertEqual(readings[2].timestamp_seconds, 72.0)

    def test_impossible_numeric_value_fault(self):
        readings = readings_for(
            fault_scenario=FaultScenario.IMPOSSIBLE_NUMERIC_VALUE,
            fault_step=1,
        )

        self.assertTrue(math.isnan(readings[1].blade_elevation))

    def test_sudden_unrealistic_elevation_jump_fault(self):
        readings = readings_for(
            fault_scenario=FaultScenario.SUDDEN_UNREALISTIC_ELEVATION_JUMP,
            fault_step=1,
            unrealistic_jump=50.0,
        )

        self.assertEqual(readings[1].blade_elevation, 155.5)

    def test_position_outside_terrain_profile_fault(self):
        readings = readings_for(
            fault_scenario=FaultScenario.POSITION_OUTSIDE_TERRAIN_PROFILE,
            fault_step=1,
        )

        self.assertGreater(readings[1].position, terrain_profile().max_position)


if __name__ == "__main__":
    unittest.main()
