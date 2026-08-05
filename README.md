# GradeFlow Terrain Control Simulator

GradeFlow is a small local simulator for a one-dimensional grade-control loop.
It is built from three parts:

- `cpp/`: C++17 terrain interpolation, grade-error calculation, guidance, diagnostics, and command-line adapter.
- `simulator/`: Python telemetry generator, API, demo data generation, and integration tests.
- `dashboard/`: Angular dashboard that reads the Python API.

The project is educational software. It does not connect to real sensors,
GNSS, CAN bus, hydraulics, or machine-control hardware.

## Control Model

Terrain is stored as ordered position/elevation points. The C++ core uses
linear interpolation between adjacent points.

The grade-error convention is:

```text
signed_grade_error = actual_blade_elevation - target_elevation
```

Positive error means the blade is above target and the guidance is `LOWER`.
Negative error means the blade is below target and the guidance is `RAISE`.
Errors within tolerance produce `HOLD`. Invalid or unreliable input produces
`SAFE_STOP`.

## Fault Handling

The C++ core emits diagnostics for unreliable control input:

- non-finite numeric input
- invalid tolerance
- unavailable sensor
- stale or future-dated reading
- position outside the terrain profile
- unrealistic blade-elevation jump

Diagnostics include timestamp, component, severity, fault code, and message.
Recurring faults are deduplicated by the Python bridge so repeated failures do
not grow logs without bound.

## Local Checks

Build and test C++:

```bash
cmake -S cpp -B cpp/build
cmake --build cpp/build
ctest --test-dir cpp/build --output-on-failure
```

Run Python tests:

```bash
PYTHONPATH=simulator/src python3 -m unittest discover -s simulator/tests
```

Build and test the dashboard:

```bash
cd dashboard
npm ci
npm run build
npm test -- --watch=false
```

## Running The Demo

Start the API after building the C++ adapter:

```bash
PYTHONPATH=simulator/src python3 -m gradeflow_simulator.api
```

Then run the dashboard:

```bash
cd dashboard
npm start
```

Open `http://127.0.0.1:4200/`.

Generate demonstration data:

```bash
PYTHONPATH=simulator/src python3 scripts/generate_demo_data.py
```

The generated files are:

- `data/demo-normal-auto-grade-recovery.json`
- `data/demo-fault-stale-sensor-safe-stop.json`

## Limits

GradeFlow models a simple one-dimensional profile and an in-memory local API.
It is not safety-certified, real-time, embedded, or production control
software.
