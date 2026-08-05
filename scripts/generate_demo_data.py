"""Generate deterministic demonstration data through the C++ adapter."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any

from gradeflow_simulator import GradeControlBridge, MachineReading, TerrainPoint, TerrainProfile
from gradeflow_simulator.api import ApiApplication, SimulationApiService


REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"


def demo_terrain() -> TerrainProfile:
    return TerrainProfile(
        [
            TerrainPoint(0.0, 100.0),
            TerrainPoint(10.0, 103.0),
            TerrainPoint(20.0, 99.0),
            TerrainPoint(30.0, 104.0),
            TerrainPoint(40.0, 102.0),
        ]
    )


def normal_demo() -> dict[str, Any]:
    terrain = demo_terrain()
    bridge = GradeControlBridge(
        terrain,
        current_time_seconds=1.0,
        stale_after_seconds=5.0,
        max_blade_elevation_change=10.0,
    )

    positions = [0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0]
    blade_elevation = terrain.elevation_at(positions[0]) + 4.0
    response_gain = 0.55
    readings = []

    for index, position in enumerate(positions):
        target = terrain.elevation_at(position)
        if index > 0:
            blade_elevation += (target - blade_elevation) * response_gain

        reading = MachineReading(
            position=position,
            blade_elevation=blade_elevation,
            tolerance=0.35,
            timestamp_seconds=float(index),
            sensor_status="HEALTHY",
        )
        state = bridge.evaluate(reading, current_time_seconds=float(index) + 1.0)
        readings.append(
            {
                "step": index,
                "reading": asdict(reading),
                "state": state.response,
            }
        )

    return {
        "scenario": "normal_auto_grade_recovery",
        "description": (
            "Machine follows changing terrain. Initial grade error is large, "
            "automatic response gradually reduces error, and the system reaches ON_GRADE."
        ),
        "terrain": terrain_points(terrain),
        "simulation_mode": "automatic",
        "response_gain": response_gain,
        "acceptance_markers": {
            "initial_guidance": readings[0]["state"]["evaluation"]["guidance"],
            "initial_absolute_grade_error": readings[0]["state"]["evaluation"][
                "absolute_grade_error"
            ],
            "final_grade_status": readings[-1]["state"]["evaluation"]["grade_status"],
            "final_guidance": readings[-1]["state"]["evaluation"]["guidance"],
        },
        "readings": readings,
    }


def fault_demo() -> dict[str, Any]:
    terrain = demo_terrain()
    service = SimulationApiService(terrain_profile=terrain)
    service.set_mode({"mode": "automatic"})
    application = ApiApplication(service)

    normal_response = application.handle("POST", "/api/simulation/start")
    set_fault_response = application.handle("POST", "/api/faults/stale_timestamp")
    fault_response = application.handle("POST", "/api/simulation/start")
    diagnostics_response = application.handle("GET", "/api/diagnostics")

    return {
        "scenario": "stale_sensor_safe_stop",
        "description": (
            "Machine is following terrain, GNSS/sensor timestamp becomes stale, "
            "the C++ core produces SAFE_STOP, and diagnostics are available for dashboard warning display."
        ),
        "terrain": terrain_points(terrain),
        "simulation_mode": "automatic",
        "dashboard_expected": {
            "guidance_warning": "SAFE_STOP",
            "diagnostic_panel_has_event": True,
        },
        "api_sequence": [
            {"endpoint": "POST /api/simulation/start", "response": normal_response.body},
            {
                "endpoint": "POST /api/faults/stale_timestamp",
                "response": set_fault_response.body,
            },
            {"endpoint": "POST /api/simulation/start", "response": fault_response.body},
            {"endpoint": "GET /api/diagnostics", "response": diagnostics_response.body},
        ],
        "acceptance_markers": {
            "fault_guidance": fault_response.body["state"]["evaluation"]["guidance"],
            "fault_grade_status": fault_response.body["state"]["evaluation"][
                "grade_status"
            ],
            "diagnostic_fault_code": diagnostics_response.body["events"][0][
                "fault_code"
            ],
        },
    }


def terrain_points(terrain: TerrainProfile) -> list[dict[str, float]]:
    return [
        {"position": point.position, "elevation": point.elevation}
        for point in terrain.points
    ]


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write_json(DATA_DIR / "demo-normal-auto-grade-recovery.json", normal_demo())
    write_json(DATA_DIR / "demo-fault-stale-sensor-safe-stop.json", fault_demo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
