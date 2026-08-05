"""Command-line entry point for simulated telemetry export."""

from __future__ import annotations

import argparse
from typing import Iterable, List

from .telemetry import FaultScenario, SimulationConfig, SimulationMode, TelemetrySimulator
from .terrain import TerrainPoint, TerrainProfile


def parse_terrain_points(raw_points: str) -> TerrainProfile:
    points: List[TerrainPoint] = []
    for raw_point in raw_points.split(","):
        position, elevation = raw_point.split(":", 1)
        points.append(TerrainPoint(float(position), float(elevation)))
    return TerrainProfile(points)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate simulated Gradeflow machine telemetry."
    )
    parser.add_argument(
        "--terrain",
        default="0:100,10:101,20:99",
        help="Comma-separated position:elevation terrain points.",
    )
    parser.add_argument(
        "--mode",
        choices=[mode.value for mode in SimulationMode],
        default=SimulationMode.MANUAL.value,
    )
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--start-position", type=float, default=0.0)
    parser.add_argument("--speed", type=float, default=2.5)
    parser.add_argument("--step-seconds", type=float, default=1.0)
    parser.add_argument("--start-timestamp", type=float, default=0.0)
    parser.add_argument("--tolerance", type=float, default=0.1)
    parser.add_argument("--blade-offset", type=float, default=0.0)
    parser.add_argument("--noise-stddev", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument(
        "--fault",
        choices=[scenario.value for scenario in FaultScenario],
        default=FaultScenario.NONE.value,
    )
    parser.add_argument("--fault-step", type=int, default=0)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = SimulationConfig(
        terrain_profile=parse_terrain_points(args.terrain),
        mode=SimulationMode(args.mode),
        reading_count=args.count,
        start_position=args.start_position,
        speed_units_per_second=args.speed,
        step_seconds=args.step_seconds,
        start_timestamp_seconds=args.start_timestamp,
        tolerance=args.tolerance,
        blade_offset=args.blade_offset,
        noise_stddev=args.noise_stddev,
        random_seed=args.seed,
        fault_scenario=FaultScenario(args.fault),
        fault_step=args.fault_step,
    )

    for reading in TelemetrySimulator(config).generate():
        print(reading.to_cli_contract())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
