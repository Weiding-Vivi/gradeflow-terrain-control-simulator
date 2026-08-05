"""Deterministic simulated machine telemetry generation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
import random
from typing import List, Optional

from .terrain import TerrainProfile


class SimulationMode(Enum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"


class FaultScenario(Enum):
    NONE = "none"
    SENSOR_UNAVAILABLE = "sensor_unavailable"
    STALE_TIMESTAMP = "stale_timestamp"
    IMPOSSIBLE_NUMERIC_VALUE = "impossible_numeric_value"
    SUDDEN_UNREALISTIC_ELEVATION_JUMP = "sudden_unrealistic_elevation_jump"
    POSITION_OUTSIDE_TERRAIN_PROFILE = "position_outside_terrain_profile"


@dataclass(frozen=True)
class MachineReading:
    """Telemetry fields accepted by the C++ grade-control core."""

    position: float
    blade_elevation: float
    tolerance: float
    timestamp_seconds: float
    sensor_status: str

    def to_cli_contract(self) -> str:
        return (
            f"position={self.position:.6f} "
            f"blade_elevation={self.blade_elevation:.6f} "
            f"tolerance={self.tolerance:.6f} "
            f"timestamp_seconds={self.timestamp_seconds:.6f} "
            f"sensor_status={self.sensor_status}"
        )


@dataclass(frozen=True)
class SimulationConfig:
    terrain_profile: TerrainProfile
    mode: SimulationMode = SimulationMode.MANUAL
    reading_count: int = 10
    start_position: float = 0.0
    speed_units_per_second: float = 1.0
    step_seconds: float = 1.0
    start_timestamp_seconds: float = 0.0
    tolerance: float = 0.1
    blade_offset: float = 0.0
    noise_stddev: float = 0.0
    random_seed: Optional[int] = None
    automatic_response: float = 0.65
    fault_scenario: FaultScenario = FaultScenario.NONE
    fault_step: int = 0
    stale_age_seconds: float = 60.0
    unrealistic_jump: float = 25.0


class TelemetrySimulator:
    """Generates simulated machine readings without hardware integration."""

    def __init__(self, config: SimulationConfig) -> None:
        if config.reading_count < 1:
            raise ValueError("reading_count must be at least one")
        if config.step_seconds <= 0.0 or not math.isfinite(config.step_seconds):
            raise ValueError("step_seconds must be finite and positive")
        if not math.isfinite(config.speed_units_per_second):
            raise ValueError("speed_units_per_second must be finite")
        if config.noise_stddev < 0.0 or not math.isfinite(config.noise_stddev):
            raise ValueError("noise_stddev must be finite and non-negative")
        if config.automatic_response < 0.0 or config.automatic_response > 1.0:
            raise ValueError("automatic_response must be between zero and one")
        if not math.isfinite(config.tolerance):
            raise ValueError("tolerance must be finite")

        self._config = config
        self._random = random.Random(config.random_seed)

    def generate(self) -> List[MachineReading]:
        readings: List[MachineReading] = []
        automatic_blade: Optional[float] = None

        for step in range(self._config.reading_count):
            position = self._position_for_step(step)
            timestamp = (
                self._config.start_timestamp_seconds
                + step * self._config.step_seconds
            )
            target_elevation = self._config.terrain_profile.elevation_at(position)

            if target_elevation is None:
                blade_elevation = (
                    automatic_blade
                    if automatic_blade is not None
                    else self._config.blade_offset
                )
            elif self._config.mode == SimulationMode.MANUAL:
                blade_elevation = target_elevation + self._config.blade_offset
            else:
                desired_blade = target_elevation + self._config.blade_offset
                if automatic_blade is None:
                    automatic_blade = desired_blade
                else:
                    automatic_blade += (
                        desired_blade - automatic_blade
                    ) * self._config.automatic_response
                blade_elevation = automatic_blade

            blade_elevation += self._noise()

            sensor_status = "HEALTHY"
            if step == self._config.fault_step:
                position, blade_elevation, timestamp, sensor_status = self._apply_fault(
                    position=position,
                    blade_elevation=blade_elevation,
                    timestamp=timestamp,
                    sensor_status=sensor_status,
                )

            readings.append(
                MachineReading(
                    position=position,
                    blade_elevation=blade_elevation,
                    tolerance=self._config.tolerance,
                    timestamp_seconds=timestamp,
                    sensor_status=sensor_status,
                )
            )

        return readings

    def _position_for_step(self, step: int) -> float:
        return (
            self._config.start_position
            + step * self._config.speed_units_per_second * self._config.step_seconds
        )

    def _noise(self) -> float:
        if self._config.noise_stddev == 0.0:
            return 0.0
        return self._random.gauss(0.0, self._config.noise_stddev)

    def _apply_fault(
        self,
        *,
        position: float,
        blade_elevation: float,
        timestamp: float,
        sensor_status: str,
    ) -> tuple[float, float, float, str]:
        scenario = self._config.fault_scenario
        if scenario == FaultScenario.NONE:
            return position, blade_elevation, timestamp, sensor_status
        if scenario == FaultScenario.SENSOR_UNAVAILABLE:
            return position, blade_elevation, timestamp, "UNHEALTHY"
        if scenario == FaultScenario.STALE_TIMESTAMP:
            return (
                position,
                blade_elevation,
                timestamp - self._config.stale_age_seconds,
                sensor_status,
            )
        if scenario == FaultScenario.IMPOSSIBLE_NUMERIC_VALUE:
            return position, math.nan, timestamp, sensor_status
        if scenario == FaultScenario.SUDDEN_UNREALISTIC_ELEVATION_JUMP:
            return (
                position,
                blade_elevation + self._config.unrealistic_jump,
                timestamp,
                sensor_status,
            )
        if scenario == FaultScenario.POSITION_OUTSIDE_TERRAIN_PROFILE:
            outside_position = (
                self._config.terrain_profile.max_position
                + abs(self._config.speed_units_per_second * self._config.step_seconds)
                + 1.0
            )
            return outside_position, blade_elevation, timestamp, sensor_status

        raise ValueError(f"unsupported fault scenario: {scenario}")
