#!/usr/bin/env python3
"""AutoDNA-Nano command-line runner.

  python run.py --sim  --samples samples.csv             # dry run, writes gcode + log
  python run.py --gazebo --samples samples.csv           # Gazebo digital twin (start the world first:
                                                         #   bash sim/run_gazebo.sh does both)
  python run.py --host http://autodna.local:7125 --samples samples.csv
"""
import argparse, csv, json, logging, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import yaml
from autodna.deck import Deck
from autodna.hardware import Robot
from autodna.engine import ProtocolEngine
from autodna.transport import SimTransport, MoonrakerTransport
from autodna import minknow_bridge as mk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

ap = argparse.ArgumentParser()
mode = ap.add_mutually_exclusive_group()
mode.add_argument("--sim", action="store_true", help="fast dry run (no visualisation)")
mode.add_argument("--gazebo", action="store_true", help="run on the Gazebo digital twin")
ap.add_argument("--host", default="http://autodna.local:7125")
ap.add_argument("--samples", required=True, help="CSV with sample_id[,barcode][,cells]")
ap.add_argument("--protocol", default=os.path.join(HERE, "protocols/gdna_magbead_4x.yaml"))
ap.add_argument("--kit", default="SQK-NBD114.24")
ap.add_argument("--flow-cell", default="FAX00000")
ap.add_argument("--experiment", default="autodna_run")
ap.add_argument("--out", default="run_out")
g = ap.add_argument_group("gazebo twin")
g.add_argument("--speed", type=float, default=8.0, help="motion playback x real time (default 8)")
g.add_argument("--idle-speed", type=float, default=60.0, help="incubation / wait playback x real time")
g.add_argument("--seq-seconds", type=float, default=45.0, help="wall seconds for the simulated MinION run")
g.add_argument("--twin-params", default=os.path.join(ROOT, "sim", "twin.yaml"))
g.add_argument("--world", default="autodna_nano")
g.add_argument("--no-sequencing", action="store_true", help="stop after extraction")
a = ap.parse_args()

logging.basicConfig(level=logging.WARNING if a.gazebo else logging.INFO,
                    format="%(asctime)s %(name)s %(message)s")
os.makedirs(a.out, exist_ok=True)
log_path = os.path.join(a.out, "run_log.jsonl")
samples = list(csv.DictReader(open(a.samples)))
deck = Deck(os.path.join(HERE, "config/deck.yaml"))

twin = scene = None
if a.gazebo:
    from autodna.gazebo.scene import Scene
    from autodna.gazebo.twin import Twin
    from autodna.gazebo.transport import GazeboTransport
    twin_params = yaml.safe_load(open(a.twin_params))
    protocol_params = yaml.safe_load(open(a.protocol))["params"]
    print(f"Connecting to Gazebo world '{a.world}' ...")
    scene = Scene(a.world)
    twin = Twin(deck, twin_params, samples, protocol_params)
    transport = GazeboTransport(deck, scene, twin, speed=a.speed, idle_speed=a.idle_speed)
elif a.sim:
    transport = SimTransport()
else:
    transport = MoonrakerTransport(a.host)

robot = Robot(transport, deck, os.path.join(HERE, "config/liquid_classes.yaml"))
eng = ProtocolEngine(robot, a.protocol, samples, log_path=log_path,
                     interactive=not (a.sim or a.gazebo))

print(eng.setup_sheet())
if a.gazebo:
    twin.load_reservoir(eng.reagent_loads_ul())
    transport.reset_scene()
    print(f"\nPlayback: motion x{a.speed:g}, incubations x{a.idle_speed:g} "
          f"(protocol clock = real kinematics). Status topic: /autodna/status\n")
summary = eng.run()
print(json.dumps(summary, indent=2))

if a.sim or a.gazebo:
    with open(os.path.join(a.out, "sim_gcode.txt"), "w") as f:
        f.write("\n".join(transport.lines))

if a.gazebo:
    rep = twin.report()
    with open(os.path.join(a.out, "twin_report.json"), "w") as f:
        json.dump(rep, f, indent=2)
    with open(os.path.join(a.out, "twin_events.jsonl"), "w") as f:
        f.writelines(json.dumps(e) + "\n" for e in twin.events)
    print("\nDigital-twin extraction report (toy mass balance; see sim/twin.yaml):")
    print(f"  {'sample':<12}{'eluate uL':>10}{'DNA ng':>9}{'ng/uL':>8}{'recov %':>9}{'EtOH@EB uL':>12}{'dry min':>9}")
    for s in rep["samples"]:
        print(f"  {s['sample']:<12}{s['eluate_ul']:>10}{s['eluate_ng']:>9.0f}{s['conc_ng_ul']:>8}"
              f"{s['recovery_pct']:>9}{s['residual_etoh_at_eb_ul']:>12}{s['pellet_dry_min']:>9}")
    print(f"  reservoir left (uL): " + ", ".join(f"{k} {v['left_ul']:.0f}" for k, v in rep["reservoir"].items()))
    tot = sum(transport.time_by.values())
    print(f"\nProtocol time from kinematics: {tot / 60:.1f} min  (" +
          ", ".join(f"{k} {v / 60:.1f}" for k, v in sorted(transport.time_by.items(), key=lambda kv: -kv[1])) + ")")
    warns = [e for e in twin.events if e["level"] == "warn"]
    print(f"\nTwin warnings: {len(warns)}  (details: {os.path.join(a.out, 'twin_events.jsonl')})")
    for e in warns:
        print(f"  - [{e['where']}, step {e['step']}{', x' + str(e['count']) if e['count'] > 1 else ''}] {e['msg']}")

    if not a.no_sequencing:
        from autodna.gazebo.sequencing import SequencingPhase
        seq = SequencingPhase(transport, samples, a.kit, twin_params["sequencing"], a.out, a.flow_cell,
                              seq_seconds=a.seq_seconds)
        s = seq.run(rep["samples"])
        print(f"\nSIMULATED MinION run ({s['kit']}, {s['run_hours']:.0f} h, {s['pores_initial']} pores, "
              f"occupancy {s['occupancy']}): {s['total_gb']} Gb total")
        for p in s["per_sample"]:
            print(f"  {p['barcode'] or '-':<10} {p['sample']:<12} {p['gb']:>6.2f} Gb  "
                  f"{p['reads_k']:>7.0f} k reads  ~{p['coverage_x']}x of a "
                  f"{twin_params['sequencing']['genome_size_gb']} Gb genome")
        with open(os.path.join(a.out, "twin_events.jsonl"), "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in twin.events)

sheet = mk.write_sample_sheet(samples, os.path.join(a.out, "minknow_sample_sheet.csv"),
                              a.flow_cell, a.kit, a.experiment)
print(f"\nSample sheet: {sheet}")
print(mk.start_hint("MN00000", a.kit, a.experiment, sheet))
print(mk.analysis_hint(a.kit))
