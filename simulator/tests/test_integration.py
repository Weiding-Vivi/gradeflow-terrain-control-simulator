import os
import stat
import tempfile
import unittest
from pathlib import Path

from gradeflow_simulator import (
    CppAdapterError,
    FaultScenario,
    GradeControlBridge,
    SimulationConfig,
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


def adapter_path():
    return Path(__file__).resolve().parents[2] / "cpp" / "build" / "gradeflow_adapter"


def one_reading(**overrides):
    values = {
        "terrain_profile": terrain_profile(),
        "reading_count": 1,
        "start_position": 5.0,
        "speed_units_per_second": 0.0,
        "start_timestamp_seconds": 100.0,
        "tolerance": 0.25,
        "blade_offset": 0.0,
        "noise_stddev": 0.0,
    }
    values.update(overrides)
    return TelemetrySimulator(SimulationConfig(**values)).generate()[0]


class PythonToCppIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.bridge = GradeControlBridge(
            terrain_profile(),
            adapter_path=adapter_path(),
            current_time_seconds=101.0,
            stale_after_seconds=5.0,
        )

    def test_healthy_on_grade_reading(self):
        state = self.bridge.evaluate(one_reading())

        self.assertEqual(state.evaluation["guidance"], "HOLD")
        self.assertEqual(state.evaluation["grade_status"], "ON_GRADE")
        self.assertEqual(state.evaluation["target_elevation"], 105)
        self.assertEqual(state.diagnostics, [])
        self.assertEqual(self.bridge.diagnostic_events, [])
        self.assertIs(self.bridge.latest_state, state)

    def test_out_of_tolerance_reading_uses_cpp_decision(self):
        state = self.bridge.evaluate(one_reading(blade_offset=1.0))

        self.assertEqual(state.evaluation["guidance"], "LOWER")
        self.assertEqual(state.evaluation["grade_status"], "CUT")
        self.assertEqual(state.evaluation["signed_grade_error"], 1)

    def test_sensor_failure_safe_stops(self):
        reading = one_reading(
            fault_scenario=FaultScenario.SENSOR_UNAVAILABLE,
            fault_step=0,
        )

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(state.evaluation["grade_status"], "INVALID")
        self.assertEqual(state.evaluation["reason"], "sensor status is not healthy")
        self.assertEqual(state.diagnostics[0]["component"], "grade_control_core")
        self.assertEqual(state.diagnostics[0]["severity"], "ERROR")
        self.assertEqual(state.diagnostics[0]["fault_code"], "SENSOR_UNAVAILABLE")
        self.assertEqual(self.bridge.diagnostic_events[0].repeat_count, 1)

    def test_stale_timestamp_fault_reports_diagnostic(self):
        reading = one_reading(
            fault_scenario=FaultScenario.STALE_TIMESTAMP,
            fault_step=0,
            stale_age_seconds=30.0,
        )

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(state.diagnostics[0]["fault_code"], "STALE_READING")

    def test_future_timestamp_fault_reports_diagnostic(self):
        reading = one_reading(start_timestamp_seconds=103.0)

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(state.diagnostics[0]["fault_code"], "FUTURE_READING")

    def test_impossible_numeric_fault_reports_diagnostic(self):
        reading = one_reading(
            fault_scenario=FaultScenario.IMPOSSIBLE_NUMERIC_VALUE,
            fault_step=0,
        )

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(state.diagnostics[0]["fault_code"], "NON_FINITE_INPUT")

    def test_position_outside_profile_fault_reports_diagnostic(self):
        reading = one_reading(
            fault_scenario=FaultScenario.POSITION_OUTSIDE_TERRAIN_PROFILE,
            fault_step=0,
        )

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(
            state.diagnostics[0]["fault_code"], "POSITION_OUTSIDE_PROFILE"
        )

    def test_unrealistic_jump_fault_safe_stops_when_previous_reading_exists(self):
        self.bridge.evaluate(one_reading())
        reading = one_reading(
            fault_scenario=FaultScenario.SUDDEN_UNREALISTIC_ELEVATION_JUMP,
            fault_step=0,
            unrealistic_jump=50.0,
        )

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(
            state.diagnostics[0]["fault_code"], "UNREALISTIC_ELEVATION_JUMP"
        )

    def test_invalid_tolerance_reports_diagnostic(self):
        reading = one_reading(tolerance=0.0)

        state = self.bridge.evaluate(reading)

        self.assertEqual(state.evaluation["guidance"], "SAFE_STOP")
        self.assertEqual(state.diagnostics[0]["fault_code"], "INVALID_TOLERANCE")

    def test_duplicate_recurring_faults_are_suppressed_in_bridge_log(self):
        reading = one_reading(
            fault_scenario=FaultScenario.SENSOR_UNAVAILABLE,
            fault_step=0,
        )

        self.bridge.evaluate(reading)
        self.bridge.evaluate(reading)
        self.bridge.evaluate(reading)

        self.assertEqual(len(self.bridge.diagnostic_events), 1)
        self.assertEqual(self.bridge.diagnostic_events[0].fault_code, "SENSOR_UNAVAILABLE")
        self.assertEqual(self.bridge.diagnostic_events[0].repeat_count, 3)

    def test_subprocess_failure_is_reported(self):
        bridge = GradeControlBridge(
            terrain_profile(),
            adapter_path=Path("/definitely/missing/gradeflow_adapter"),
            current_time_seconds=101.0,
            stale_after_seconds=5.0,
        )

        with self.assertRaises(CppAdapterError):
            bridge.evaluate(one_reading())

    def test_malformed_adapter_output_is_reported(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as handle:
            handle.write("#!/bin/sh\nprintf 'not json\\n'\n")
            script_path = Path(handle.name)

        try:
            script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)
            bridge = GradeControlBridge(
                terrain_profile(),
                adapter_path=script_path,
                current_time_seconds=101.0,
                stale_after_seconds=5.0,
            )

            with self.assertRaises(CppAdapterError):
                bridge.evaluate(one_reading())
        finally:
            os.unlink(script_path)

    def test_malformed_diagnostic_output_is_reported(self):
        payload = {
            "reading": {
                "position": 5,
                "blade_elevation": 105,
                "tolerance": 0.25,
                "timestamp_seconds": 100,
                "sensor_status": "HEALTHY",
            },
            "clock": {
                "current_time_seconds": 101,
                "stale_after_seconds": 5,
            },
            "evaluation": {
                "target_elevation": None,
                "signed_grade_error": None,
                "absolute_grade_error": None,
                "grade_status": "INVALID",
                "guidance": "SAFE_STOP",
                "reason": "bad diagnostic",
            },
            "diagnostics": [{"component": "grade_control_core"}],
        }
        with tempfile.NamedTemporaryFile("w", delete=False) as handle:
            handle.write("#!/bin/sh\n")
            handle.write(f"printf '{json_payload(payload)}\\n'\n")
            script_path = Path(handle.name)

        try:
            script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)
            bridge = GradeControlBridge(
                terrain_profile(),
                adapter_path=script_path,
                current_time_seconds=101.0,
                stale_after_seconds=5.0,
            )

            with self.assertRaises(CppAdapterError):
                bridge.evaluate(one_reading())
        finally:
            os.unlink(script_path)

    def test_incomplete_adapter_state_is_reported(self):
        payload = {
            "evaluation": {
                "target_elevation": 105,
                "signed_grade_error": 0,
                "absolute_grade_error": 0,
                "grade_status": "ON_GRADE",
                "guidance": "HOLD",
                "reason": "within tolerance",
            },
            "diagnostics": [],
        }
        with tempfile.NamedTemporaryFile("w", delete=False) as handle:
            handle.write("#!/bin/sh\n")
            handle.write(f"printf '{json_payload(payload)}\\n'\n")
            script_path = Path(handle.name)

        try:
            script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)
            bridge = GradeControlBridge(
                terrain_profile(),
                adapter_path=script_path,
                current_time_seconds=101.0,
                stale_after_seconds=5.0,
            )

            with self.assertRaises(CppAdapterError):
                bridge.evaluate(one_reading())
            self.assertIsNone(bridge.latest_state)
        finally:
            os.unlink(script_path)


def json_payload(payload):
    import json

    return json.dumps(payload).replace("'", "'\"'\"'")


if __name__ == "__main__":
    unittest.main()
