"""Post-extraction phase on the twin: eluate hand-off -> library prep -> MinION Mk1D run.

Rev A keeps library prep MANUAL and the gantry never enters the MinION dry zone, so this
phase animates the operator hand-offs and runs a SIMULATED sequencing run:

  active_pores(t) = P0 * exp(-t / tau)                 tau from the pore half-life
  output rate     = active_pores * occupancy * speed   occupancy scales with library load
  per barcode     = share of library input (equimolar pooling) minus unclassified reads

It is a throughput sketch for planning (does this multiplexing level give useful coverage?),
not a prediction of any real flow cell. Parameters: sim/twin.yaml -> sequencing.
"""
from __future__ import annotations
import csv, json, math, os, random
from . import geometry as G
from .scene import HIDDEN


class SequencingPhase:
    def __init__(self, tr, samples, kit: str, params: dict, out_dir: str, flow_cell: str,
                 seq_seconds: float = 45.0, echo=print):
        self.tr, self.samples, self.kit, self.out = tr, samples, kit, out_dir
        self.P, self.echo, self.flow_cell = params, echo, flow_cell
        self.seq_seconds = seq_seconds
        kits = params["kits"]
        if kit not in kits:
            raise ValueError(f"kit {kit} not in twin.yaml sequencing.kits ({', '.join(kits)})")
        self.K = kits[kit]
        self.rng = random.Random(sum(map(ord, flow_cell)))
        self.lid_angle = 0.0
        self.led = (0.25, 0.25, 0.25)

    # ------------------------------------------------------------------ helpers
    def _phase(self, label):
        self.tr.label = label
        self.echo(f"[{self.tr.clock / 60:6.1f} min] {label}")

    def _led_marker(self, rgb, glow=True):
        bx, by, bz = G.mk1d_body_deck()
        self.tr.extra_markers = [m for m in self.tr.extra_markers if m["id"] != 130]
        self.tr.extra_markers.append({"id": 130, "type": "sphere", "scale": (0.005,) * 3, "glow": glow,
                                      "pos": G.to_world(bx + G.MK1D["W"] / 2, by + 6, bz + G.MK1D["H"] + 0.5),
                                      "rgba": (*rgb, 1.0)})

    def _lid(self, angle):
        self.tr.extra_poses[G.MK1D_LID] = (*G.lid_hinge_world(), -angle, 0.0, 0.0)

    def _play(self, seconds, update, wall_s):
        self.tr._play(seconds, update, seconds / max(wall_s, 1e-3))

    @staticmethod
    def _lerp(a, b, f):
        return tuple(a[i] + (b[i] - a[i]) * f for i in range(len(a)))

    def _arc(self, a, b, f, lift=0.07):
        x, y, z = self._lerp(a, b, f)
        return (x, y, z + lift * math.sin(math.pi * f))

    # ------------------------------------------------------------------ phases
    def handoff(self):
        self._phase("HAND-OFF: operator caps the 4 eluates (S3) and moves them to the library-prep bench")
        tw = self.tr.twin
        start = [self.tr.eluate_home(i) for i in range(len(self.samples))]
        dest = [G.world_mm(x, y, G.BENCH_TOP + 2) for x, y in G.BENCH_RACK[:len(self.samples)]]

        def upd(fr):
            for i in range(len(self.samples)):
                f = max(0.0, min(1.0, fr * 1.6 - 0.2 * i))           # one tube after the other
                p = self._arc(start[i], dest[i], f, lift=0.12)
                self.tr.extra_poses[G.eluate_name(i)] = (*p, 0, 0, 0)
                c = tw.c[f"S3-{i + 1}"]                           # liquid markers follow the tube
                c.x, c.y = p[0] * 1000 - G.EXT, p[1] * 1000 - G.EXT
                c.bottom = p[2] * 1000 - G.DECK_Z + 1
        self._play(300, upd, 4.0)

    def library_prep(self, qc):
        k = self.K
        need = k["input_ng_per_sample"]
        lib = []
        for s in qc:
            use = min(s["eluate_ng"], need)
            if s["eluate_ng"] < need:
                self.tr.twin.event("warn", f"{s['sample']}: {s['eluate_ng']:.0f} ng eluted < {need} ng "
                                           f"{self.kit} input; barcode will be under-represented", s["sample"])
            lib.append(use)
        pooled_in = sum(lib)
        loaded = min(pooled_in * k["recovery"], k["load_target_ng"])
        self._phase(f"LIBRARY PREP ({self.kit}, manual, ~{k['prep_min']} min): {need} ng/sample -> "
                    f"pooled library {pooled_in * k['recovery']:.0f} ng, {loaded:.0f} ng loaded")

        lib_pose = (*G.world_mm(G.BENCH_LIB[0], G.BENCH_LIB[1], G.BENCH_TOP + 2), 0, 0, 0)

        def upd(fr):
            if fr > 0.85:
                self.tr.extra_poses[G.LIB_TUBE] = lib_pose
        self._play(k["prep_min"] * 60, upd, 6.0)
        return lib, loaded

    def load_flowcell(self):
        self._phase(f"FLOW CELL {self.flow_cell}: prime, open the Mk1D lid, insert, load library, close")
        a = G.world_mm(*G.FLOWCELL_BENCH)
        b = G.flowcell_seated_world()
        above = (b[0], b[1], b[2] + 0.06)

        def lid_open(fr):
            self.lid_angle = math.radians(100) * fr
            self._lid(self.lid_angle)
        self._play(20, lid_open, 1.0)

        def move(fr):
            if fr < 0.75:
                p = self._arc(a, above, fr / 0.75, lift=0.10)
            else:
                p = self._lerp(above, b, (fr - 0.75) / 0.25)
            self.tr.extra_poses[G.FLOWCELL] = (*p, 0, 0, 0)
        self._play(300, move, 3.0)

        def lid_close(fr):
            self._lid(math.radians(100) * (1 - fr))
        self._play(20, lid_close, 1.0)
        pores = int(self.P["pores_initial"] * self.rng.uniform(0.93, 1.05))
        self._led_marker((1.0, 0.65, 0.05))
        self._phase(f"FLOW CELL CHECK: {pores} pores available (simulated)")
        self._play(600, lambda fr: None, 2.0)
        return pores

    def sequence(self, pores0, lib, loaded):
        P, k = self.P, self.K
        hours = float(P["run_hours"])
        tau = P["pore_half_life_h"] / math.log(2)
        occ = P["occupancy_max"] * min(1.0, loaded / k["load_target_ng"]) ** 0.5
        bph = pores0 * occ * P["speed_bps"] * 3600                    # bases / h at t = 0
        share = [x / sum(lib) * (1 - P["unclassified_fraction"]) if sum(lib) else 0 for x in lib]
        rows, last_h = [], [-1]
        self._phase(f"SEQUENCING (simulated) {hours:.0f} h on MinION Mk1D, {len(lib)} barcodes, "
                    f"occupancy {occ:.2f}")

        def cum_gb(t):
            return bph * tau * (1 - math.exp(-t / tau)) / 1e9

        def upd(fr):
            t = hours * fr
            pores = pores0 * math.exp(-t / tau)
            blink = int(t * 4) % 2 == 0
            self._led_marker((0.1, 0.95, 0.2) if blink else (0.05, 0.35, 0.08), glow=blink)
            tot = cum_gb(t)
            self.tr.label = (f"SEQUENCING (simulated) {t:5.1f}/{hours:.0f} h | active pores {pores:5.0f} | "
                             f"{tot:5.2f} Gb | " + " ".join(f"{s['sample_id']} {tot * sh:.2f}"
                                                            for s, sh in zip(self.samples, share)))
            if int(t) > last_h[0]:
                last_h[0] = int(t)
                rows.append([int(t), round(pores), round(tot, 3)] + [round(tot * sh, 3) for sh in share])
        self._play(hours * 3600, upd, self.seq_seconds)
        self._led_marker((0.25, 0.25, 0.25), glow=False)

        total = cum_gb(hours)
        os.makedirs(self.out, exist_ok=True)
        with open(os.path.join(self.out, "sequencing_sim.tsv"), "w", newline="") as fh:
            w = csv.writer(fh, delimiter="\t")
            w.writerow(["hour", "active_pores", "total_gb"] + [f"{s['sample_id']}_gb" for s in self.samples])
            w.writerows(rows)
        per = []
        for s, sh in zip(self.samples, share):
            gb = total * sh
            per.append({"sample": s["sample_id"], "barcode": s.get("barcode", ""), "gb": round(gb, 2),
                        "reads_k": round(gb * 1e9 / (k["mean_read_kb"] * 1000) / 1e3, 0),
                        "coverage_x": round(gb / P["genome_size_gb"], 2)})
        return {"SIMULATED": True, "kit": self.kit, "flow_cell": self.flow_cell, "run_hours": hours,
                "pores_initial": pores0, "occupancy": round(occ, 3), "loaded_ng": round(loaded, 0),
                "total_gb": round(total, 2), "unclassified_gb": round(total * P["unclassified_fraction"], 2),
                "per_sample": per}

    # ------------------------------------------------------------------ main
    def run(self, qc):
        self.handoff()
        lib, loaded = self.library_prep(qc)
        pores = self.load_flowcell()
        summary = self.sequence(pores, lib, loaded)
        with open(os.path.join(self.out, "sequencing_summary_sim.json"), "w") as fh:
            json.dump(summary, fh, indent=2)
        self.tr.label = (f"DONE (simulated): {summary['total_gb']} Gb in {summary['run_hours']:.0f} h; "
                         + ", ".join(f"{p['sample']} {p['coverage_x']}x" for p in summary["per_sample"]))
        self.tr._render(force=True)
        return summary
