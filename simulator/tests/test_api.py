import json
import unittest
from pathlib import Path

from gradeflow_simulator import TerrainPoint, TerrainProfile
from gradeflow_simulator.api import ApiApplication, SimulationApiService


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


class ApiApplicationTests(unittest.TestCase):
    def setUp(self):
        self.app = ApiApplication(
            SimulationApiService(
                terrain_profile=terrain_profile(),
                adapter_path=adapter_path(),
            )
        )

    def test_status_and_terrain_endpoints(self):
        status = self.app.handle("GET", "/api/status")
        terrain = self.app.handle("GET", "/api/terrain")

        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.body["running"])
        self.assertEqual(status.body["mode"], "manual")
        self.assertEqual(terrain.status_code, 200)
        self.assertEqual(len(terrain.body["points"]), 3)

    def test_start_evaluates_one_reading_through_cpp(self):
        response = self.app.handle("POST", "/api/simulation/start")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.body["status"]["running"])
        self.assertEqual(response.body["state"]["evaluation"]["guidance"], "HOLD")
        self.assertEqual(response.body["state"]["diagnostics"], [])

    def test_stop_and_reset_endpoints(self):
        self.app.handle("POST", "/api/simulation/start")
        stop = self.app.handle("POST", "/api/simulation/stop")
        reset = self.app.handle("POST", "/api/simulation/reset")

        self.assertEqual(stop.status_code, 200)
        self.assertFalse(stop.body["running"])
        self.assertEqual(reset.status_code, 200)
        self.assertFalse(reset.body["running"])
        self.assertEqual(reset.body["step_index"], 0)
        self.assertIsNone(reset.body["latest_state"])

    def test_fault_endpoint_affects_next_reading_and_diagnostics(self):
        fault = self.app.handle("POST", "/api/faults/sensor_unavailable")
        started = self.app.handle("POST", "/api/simulation/start")
        diagnostics = self.app.handle("GET", "/api/diagnostics")

        self.assertEqual(fault.status_code, 200)
        self.assertEqual(started.body["state"]["evaluation"]["guidance"], "SAFE_STOP")
        self.assertEqual(
            started.body["state"]["diagnostics"][0]["fault_code"],
            "SENSOR_UNAVAILABLE",
        )
        self.assertEqual(diagnostics.status_code, 200)
        self.assertEqual(diagnostics.body["events"][0]["repeat_count"], 1)

    def test_mode_endpoint_accepts_automatic(self):
        response = self.app.handle(
            "POST",
            "/api/mode",
            json.dumps({"mode": "automatic"}),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.body["mode"], "automatic")

    def test_bad_mode_and_unknown_endpoint_report_errors(self):
        bad_mode = self.app.handle("POST", "/api/mode", json.dumps({"mode": "fast"}))
        missing = self.app.handle("GET", "/api/missing")

        self.assertEqual(bad_mode.status_code, 400)
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
