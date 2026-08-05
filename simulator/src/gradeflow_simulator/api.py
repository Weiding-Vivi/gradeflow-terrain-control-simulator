"""Lightweight local HTTP API for the simulator."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .integration import CppAdapterError, GradeControlBridge
from .telemetry import (
    FaultScenario,
    SimulationConfig,
    SimulationMode,
    TelemetrySimulator,
)
from .terrain import TerrainPoint, TerrainProfile


class ApiError(ValueError):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class ApiResponse:
    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        self.status_code = status_code
        self.body = body


class SimulationApiService:
    """Local API state machine backed by the C++ grade-control adapter."""

    def __init__(
        self,
        *,
        terrain_profile: TerrainProfile | None = None,
        adapter_path: Path | None = None,
    ) -> None:
        self.terrain_profile = terrain_profile or TerrainProfile(
            [
                TerrainPoint(0.0, 100.0),
                TerrainPoint(10.0, 110.0),
                TerrainPoint(20.0, 90.0),
            ]
        )
        self.mode = SimulationMode.MANUAL
        self.fault_scenario = FaultScenario.NONE
        self.running = False
        self.step_index = 0
        self.speed_units_per_second = 5.0
        self.step_seconds = 1.0
        self.tolerance = 0.25
        self.blade_offset = 0.0
        self._adapter_path = adapter_path
        self.bridge = GradeControlBridge(
            self.terrain_profile,
            adapter_path=self._adapter_path,
            current_time_seconds=1.0,
            stale_after_seconds=5.0,
        )

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "mode": self.mode.value,
            "fault": self.fault_scenario.value,
            "step_index": self.step_index,
            "latest_state": self._latest_state_body(),
        }

    def terrain(self) -> dict[str, Any]:
        return {
            "points": [
                {"position": point.position, "elevation": point.elevation}
                for point in self.terrain_profile.points
            ]
        }

    def diagnostics(self) -> dict[str, Any]:
        return {
            "events": [
                _sanitize(asdict(event)) for event in self.bridge.diagnostic_events
            ]
        }

    def start(self) -> dict[str, Any]:
        self.running = True
        return self._evaluate_next_reading()

    def stop(self) -> dict[str, Any]:
        self.running = False
        return self.status()

    def reset(self) -> dict[str, Any]:
        self.running = False
        self.step_index = 0
        self.fault_scenario = FaultScenario.NONE
        self.bridge = GradeControlBridge(
            self.terrain_profile,
            adapter_path=self._adapter_path,
            current_time_seconds=1.0,
            stale_after_seconds=5.0,
        )
        return self.status()

    def set_fault(self, fault_type: str) -> dict[str, Any]:
        self.fault_scenario = _parse_fault(fault_type)
        return self.status()

    def set_mode(self, body: dict[str, Any]) -> dict[str, Any]:
        raw_mode = body.get("mode")
        if not isinstance(raw_mode, str):
            raise ApiError(400, "mode is required")
        try:
            self.mode = SimulationMode(raw_mode.lower())
        except ValueError as error:
            raise ApiError(400, f"unsupported mode: {raw_mode}") from error
        return self.status()

    def _evaluate_next_reading(self) -> dict[str, Any]:
        reading = TelemetrySimulator(
            SimulationConfig(
                terrain_profile=self.terrain_profile,
                mode=self.mode,
                reading_count=1,
                start_position=(
                    self.terrain_profile.min_position
                    + self.step_index
                    * self.speed_units_per_second
                    * self.step_seconds
                ),
                speed_units_per_second=0.0,
                step_seconds=self.step_seconds,
                start_timestamp_seconds=self.step_index * self.step_seconds,
                tolerance=self.tolerance,
                blade_offset=self.blade_offset,
                fault_scenario=self.fault_scenario,
                fault_step=0,
            )
        ).generate()[0]
        current_time = self.step_index * self.step_seconds + 1.0
        state = self.bridge.evaluate(reading, current_time_seconds=current_time)
        self.step_index += 1
        return {"status": self.status(), "state": self._state_body(state.response)}

    def _latest_state_body(self) -> dict[str, Any] | None:
        if self.bridge.latest_state is None:
            return None
        return self._state_body(self.bridge.latest_state.response)

    @staticmethod
    def _state_body(response: dict[str, Any]) -> dict[str, Any]:
        return _sanitize(response)


class ApiApplication:
    def __init__(self, service: SimulationApiService | None = None) -> None:
        self.service = service or SimulationApiService()

    def handle(self, method: str, raw_path: str, body: str = "") -> ApiResponse:
        path = urlparse(raw_path).path
        try:
            if method == "GET" and path == "/api/status":
                return ApiResponse(200, self.service.status())
            if method == "GET" and path == "/api/terrain":
                return ApiResponse(200, self.service.terrain())
            if method == "GET" and path == "/api/diagnostics":
                return ApiResponse(200, self.service.diagnostics())
            if method == "POST" and path == "/api/simulation/start":
                return ApiResponse(200, self.service.start())
            if method == "POST" and path == "/api/simulation/stop":
                return ApiResponse(200, self.service.stop())
            if method == "POST" and path == "/api/simulation/reset":
                return ApiResponse(200, self.service.reset())
            if method == "POST" and path.startswith("/api/faults/"):
                return ApiResponse(200, self.service.set_fault(path.rsplit("/", 1)[-1]))
            if method == "POST" and path == "/api/mode":
                return ApiResponse(200, self.service.set_mode(_parse_json_body(body)))
            raise ApiError(404, "endpoint not found")
        except ApiError as error:
            return ApiResponse(error.status_code, {"error": error.message})
        except CppAdapterError as error:
            return ApiResponse(502, {"error": str(error)})


def create_http_handler(application: ApiApplication) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._send(application.handle("GET", self.path))

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8") if length else ""
            self._send(application.handle("POST", self.path, body))

        def _send(self, response: ApiResponse) -> None:
            payload = json.dumps(response.body).encode("utf-8")
            self.send_response(response.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), create_http_handler(ApiApplication()))
    server.serve_forever()


def _parse_json_body(body: str) -> dict[str, Any]:
    if not body:
        return {}
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as error:
        raise ApiError(400, "request body must be valid JSON") from error
    if not isinstance(parsed, dict):
        raise ApiError(400, "request body must be a JSON object")
    return parsed


def _parse_fault(fault_type: str) -> FaultScenario:
    normalized = fault_type.strip().lower().replace("-", "_")
    if normalized in {"none", "clear"}:
        return FaultScenario.NONE
    try:
        return FaultScenario(normalized)
    except ValueError as error:
        raise ApiError(400, f"unsupported fault: {fault_type}") from error


def _sanitize(value: Any) -> Any:
    if is_dataclass(value):
        return _sanitize(asdict(value))
    if isinstance(value, dict):
        return {key: _sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


if __name__ == "__main__":
    run()
