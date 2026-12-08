# AutoDNA-Nano — Gazebo digital twin

Runs the **real orchestrator** (`software/autodna`: `ProtocolEngine` → `Robot` → G-code) against a
Gazebo Harmonic model of the machine instead of Klipper/Moonraker. You watch the extraction
protocol execute on the deck, then an animated hand-off to manual library prep and a
**simulated** MinION Mk1D run.

```
ProtocolEngine ──► Robot ──► G-code ──► GazeboTransport ──► Gazebo (poses, markers, status topic)
 (unchanged)      (unchanged)              │
                                           └──► process twin: liquids, beads, DNA, checks
```

## Install (once)

Gazebo runs inside WSL2 (Ubuntu 24.04) and shows its window on the Windows desktop through WSLg.

```bash
# inside WSL Ubuntu, from the project root (needs internet: disconnect VPNs that break WSL networking)
sudo bash sim/setup_wsl.sh        # Gazebo Harmonic + python3-gz-transport13/msgs10 + numpy/yaml
```

## Run

From Windows, double-click `sim\run_gazebo.cmd`, or from PowerShell / cmd:

```
sim\run_gazebo.cmd
sim\run_gazebo.cmd --speed 20 --kit SQK-RBK114.24
```

From WSL / Linux:

```bash
bash sim/run_gazebo.sh [run.py options]
```

The script rebuilds the world from `software/config/deck.yaml`, starts Gazebo (GPU rendering via
Mesa D3D12 on WSLg), and runs `software/run.py --gazebo`. Useful options:

| option | default | meaning |
|---|---|---|
| `--speed` | 8 | motion playback × real time (the protocol clock always uses real kinematics) |
| `--idle-speed` | 60 | playback × real time for incubations and temperature waits |
| `--seq-seconds` | 45 | wall-clock seconds for the simulated 72 h MinION run |
| `--samples` | `software/samples_example.csv` | `sample_id,barcode[,cells]` (1–4 samples) |
| `--kit` | `SQK-NBD114.24` | library kit (`SQK-RBK114.24` also defined in `twin.yaml`) |
| `--no-sequencing` | off | stop after extraction |
| `--out` | `sim_out_gazebo` | output folder |

At the default `--speed 8` a full run (extraction + hand-off + sequencing) takes about 17 min of
wall time; `--speed 25` about 6 min. Twin results do not depend on the playback speed.

## What you see

* **Gantry**: X beam, X carriage, Z stage with the pipette head (P03 mesh), syringe and moving
  plunger. Motion follows the G-code feed rates exactly.
* **Tips**: 2 × 96 individual tips. The twin attaches a tip when the cone is pressed into a rack
  position and releases it when the cone is pulled up through the S1 fork; stripped tips drop
  into the under-deck bin.
* **Magnet carrier** (P02, inside the translucent thermo-mag housing) rises to engage.
* **Liquids** (GUI markers): volumes in the S2 sample tubes, the S5 reservoir channels, the tip,
  the S3 eluate tubes and the waste carboy, coloured by composition (pink = cells, red = lysis,
  brown = suspended beads, greens = washes, blue = ethanol, violet = EB). A dark bead pellet
  forms on the magnet side of each tube when the magnet is engaged.
* **Status LEDs**: S2 heater (blue → red with temperature), S3 cold block (cyan at ≤ 8 °C),
  MinION (amber = flow-cell check, blinking green = sequencing).
* **Status panel** (right dock, "AutoDNA-Nano status"): protocol clock, current step, temperatures,
  magnet, tips used, twin warnings. The same text is on topic `/autodna/status`.

## Outputs (`sim_out_gazebo/`)

| file | content |
|---|---|
| `run_log.jsonl` | the engine's normal audit trail |
| `sim_gcode.txt` | every G-code line with its protocol time |
| `twin_report.json` | per sample: eluate volume / ng / ng·µL⁻¹, DNA sent to waste, bead loss, residual ethanol when EB was added, pellet dry time; reservoir volumes left |
| `twin_events.jsonl` | every twin warning (spills, starved aspirations, overflow, bead loss, geometry) |
| `sequencing_sim.tsv`, `sequencing_summary_sim.json` | **simulated** run: hourly pores / Gb per barcode, final Gb, reads, coverage |
| `minknow_sample_sheet.csv` | same MinKNOW sample sheet the real run writes |

## How it works

* `sim/build_world.py` generates `sim/worlds/autodna_nano.sdf` from `deck.yaml` and the CAD STLs
  (`cad/stl`). Re-run it (the launch script does) after editing the deck or CAD.
* Every moving part is a **static** model moved with `/world/autodna_nano/set_pose_vector`.
  There is no physics to tune: what moves is exactly what the G-code commands.
* `software/autodna/gazebo/`
  * `geometry.py` – frames and model names shared by the builder and the driver
  * `transport.py` – `GazeboTransport`, a drop-in for `MoonrakerTransport` / `SimTransport`
  * `twin.py` – the process twin (parameters in `sim/twin.yaml`)
  * `sequencing.py` – hand-off, library prep, flow-cell loading and the simulated MinION run
  * `scene.py` – gz-transport client (poses, markers, status)

## Limits: read before trusting a number

* The process twin is a **toy mass balance**. Its value is in *relative* and *logical* checks
  (does liquid run out, does anything spill, are beads discarded, is ethanol left, does the tip
  stripper geometry work), not absolute yields. Tube and tip profiles in `twin.yaml` are
  approximations marked `MEASURE`.
* Protocol time comes from the commanded feed rates and plunger speeds, without acceleration.
  It is closer to reality than `--sim` (which counts a flat 0.6 s per move) but still a lower bound.
* The sequencing run is a **throughput sketch** (exponential pore decay × occupancy × 400 b/s) for
  planning multiplexing and coverage. It is not a prediction for any real flow cell; calibrate
  `sequencing:` in `twin.yaml` against your own runs.
* Liquids, pellets and LEDs are GUI markers. They are re-sent automatically if you reopen the GUI.

## Troubleshooting

* **`Gazebo world 'autodna_nano' is not running`**: start the world first (`run_gazebo.*` does this).
* **WSL has no internet during install** (Cisco AnyConnect and similar VPNs): disconnect the VPN,
  or set `networkingMode=mirrored` in `%UserProfile%\.wslconfig` and run `wsl --shutdown`.
* **Slow or black window**: check `glxinfo -B` in WSL with `GALLIUM_DRIVER=d3d12`; set
  `MESA_D3D12_DEFAULT_ADAPTER_NAME` to part of your GPU's name, or unset `GALLIUM_DRIVER` to use
  software rendering.
* **Re-running without closing Gazebo**: allowed; `run.py --gazebo` resets tips, tubes, flow cell
  and markers at start.
