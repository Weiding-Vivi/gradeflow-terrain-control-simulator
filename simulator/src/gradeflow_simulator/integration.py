"""Python subprocess bridge to the C++ grade-control adapter."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from typing import Any, Dict, Optional

from .telemetry import MachineReading
from .terrain import TerrainProfile


class CppAdapterError(RuntimeError):
    """Raised when the C++ adapter fails or returns unusable output."""


@dataclass(frozen=True)
class SimulationState:
    reading: MachineReading
    response: Dict[str, Any]

    @property
    def evaluation(self) -> Dict[str, Any]:
        return self.response["evaluation"]

    @property
    def diagnostics(self) -> list[Dict[str, Any]]:
        return self.response["diagnostics"]


@dataclass
class StoredDiagnosticEvent:
    timestamp_seconds: float | None
    last_timestamp_seconds: float | None
    component: str
    severity: str
    fault_code: str
    message: str
    repeat_count: int = 1


def default_adapter_path() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "cpp" / "build" / "gradeflow_adapter"


class GradeControlBridge:
    """Sends simulated readings to C++ without duplicating grade decisions."""

    def __init__(
        self,
        terrain_profile: TerrainProfile,
        *,
        adapter_path: Optional[Path] = None,
        current_time_seconds: float = 0.0,
        stale_after_seconds: float = 5.0,
        max_blade_elevation_change: float = 10.0,
        timeout_seconds: float = 2.0,
    ) -> None:
        self._terrain_profile = terrain_profile
        self._adapter_path = Path(adapter_path) if adapter_path else default_adapter_path()
        self._current_time_seconds = current_time_seconds
        self._stale_after_seconds = stale_after_seconds
        self._max_blade_elevation_change = max_blade_elevation_change
        self._timeout_seconds = timeout_seconds
        self.latest_state: Optional[SimulationState] = None
        self.diagnostic_events: list[StoredDiagnosticEvent] = []

    def evaluate(
        self,
        reading: MachineReading,
        *,
        current_time_seconds: float | None = None,
    ) -> SimulationState:
        clock_time = (
            self._current_time_seconds
            if current_time_seconds is None
            else current_time_seconds
        )
        command = [
            str(self._adapter_path),
            "--terrain",
            self._format_terrain(self._terrain_profile),
            "--current-time",
            str(clock_time),
            "--stale-after",
            str(self._stale_after_seconds),
            f"position={reading.position}",
            f"blade_elevation={reading.blade_elevation}",
            f"tolerance={reading.tolerance}",
            f"timestamp_seconds={reading.timestamp_seconds}",
            f"sensor_status={reading.sensor_status}",
        ]
        if self.latest_state is not None:
            command.extend(
                [
                    "previous_blade_elevation="
                    f"{self.latest_state.reading.blade_elevation}",
                    f"max_blade_elevation_change={self._max_blade_elevation_change}",
                ]
            )

        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
            )
        except OSError as error:
            raise CppAdapterError(f"failed to start C++ adapter: {error}") from error
        except subprocess.TimeoutExpired as error:
            raise CppAdapterError("C++ adapter timed out") from error

        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip()
            raise CppAdapterError(
                f"C++ adapter exited with {completed.returncode}: {message}"
            )

        try:
            response = json.loads(completed.stdout)
        except json.JSONDecodeError as error:
            raise CppAdapterError("C++ adapter returned malformed JSON") from error

        self._validate_response(response)
        self.latest_state = SimulationState(reading=reading, response=response)
        self._record_diagnostics(self.latest_state.diagnostics)
        return self.latest_state

    @staticmethod
    def _format_terrain(terrain_profile: TerrainProfile) -> str:
        return ",".join(
            f"{point.position}:{point.elevation}" for point in terrain_profile.points
        )

    @staticmethod
    def _validate_response(response: Dict[str, Any]) -> None:
        if not isinstance(response, dict):
            raise CppAdapterError("C++ adapter JSON root must be an object")

        evaluation = response.get("evaluation")
        if not isinstance(evaluation, dict):
            raise CppAdapterError("C++ adapter response missing evaluation object")

        reading = response.get("reading")
        if not isinstance(reading, dict):
            raise CppAdapterError("C++ adapter response missing reading object")

        clock = response.get("clock")
        if not isinstance(clock, dict):
            raise CppAdapterError("C++ adapter response missing clock object")

        diagnostics = response.get("diagnostics")
        if not isinstance(diagnostics, list):
            raise CppAdapterError("C++ adapter response missing diagnostics array")

        for key in (
            "position",
            "blade_elevation",
            "tolerance",
            "timestamp_seconds",
            "sensor_status",
        ):
            if key not in reading:
                raise CppAdapterError(f"C++ adapter response missing reading.{key}")

        for key in ("current_time_seconds", "stale_after_seconds"):
            if key not in clock:
                raise CppAdapterError(f"C++ adapter response missing clock.{key}")

        for key in (
            "target_elevation",
            "signed_grade_error",
            "absolute_grade_error",
            "grade_status",
            "guidance",
            "reason",
        ):
            if key not in evaluation:
                raise CppAdapterError(f"C++ adapter response missing {key}")

        for diagnostic in diagnostics:
            if not isinstance(diagnostic, dict):
                raise CppAdapterError("diagnostic event must be an object")
            for key in (
                "timestamp_seconds",
                "component",
                "severity",
                "fault_code",
                "message",
            ):
                if key not in diagnostic:
                    raise CppAdapterError(f"diagnostic event missing {key}")

    def _record_diagnostics(self, diagnostics: list[Dict[str, Any]]) -> None:
        for diagnostic in diagnostics:
            key = (
                diagnostic["component"],
                diagnostic["severity"],
                diagnostic["fault_code"],
                diagnostic["message"],
            )
            if self.diagnostic_events:
                latest = self.diagnostic_events[-1]
                latest_key = (
                    latest.component,
                    latest.severity,
                    latest.fault_code,
                    latest.message,
                )
                if key == latest_key:
                    latest.repeat_count += 1
                    latest.last_timestamp_seconds = diagnostic["timestamp_seconds"]
                    continue

            self.diagnostic_events.append(
                StoredDiagnosticEvent(
                    timestamp_seconds=diagnostic["timestamp_seconds"],
                    last_timestamp_seconds=diagnostic["timestamp_seconds"],
                    component=diagnostic["component"],
                    severity=diagnostic["severity"],
                    fault_code=diagnostic["fault_code"],
                    message=diagnostic["message"],
                )
            )


def evaluate_one_reading(
    *,
    terrain_profile: TerrainProfile,
    reading: MachineReading,
    adapter_path: Optional[Path] = None,
    current_time_seconds: float = 0.0,
    stale_after_seconds: float = 5.0,
    max_blade_elevation_change: float = 10.0,
) -> SimulationState:
    bridge = GradeControlBridge(
        terrain_profile,
        adapter_path=adapter_path,
        current_time_seconds=current_time_seconds,
        stale_after_seconds=stale_after_seconds,
        max_blade_elevation_change=max_blade_elevation_change,
    )
    return bridge.evaluate(reading)
