"""YAML protocol engine with run log (JSONL audit trail) and setup-sheet generation."""
from __future__ import annotations
import json, logging, math, time
import yaml
from .hardware import Robot

log = logging.getLogger("autodna.engine")


class ProtocolEngine:
    def __init__(self, robot: Robot, protocol_yaml: str, samples: list[dict],
                 log_path: str = "run_log.jsonl", interactive: bool = True):
        with open(protocol_yaml) as f:
            self.p = yaml.safe_load(f)
        self.r = robot
        self.samples = samples
        self.n = len(samples)
        assert 1 <= self.n <= 4, "AutoDNA-Nano processes 1-4 samples per batch"
        self.params = self.p["params"]
        self.log_path = log_path
        self.interactive = interactive
        self.reagent_use_ul: dict[str, float] = {}

    # --------------------------------------------------------------------
    def _v(self, x):
        if isinstance(x, str) and x.startswith("{"):
            return float(eval(x.strip("{}"), {"__builtins__": {}}, dict(self.params)))
        return x

    def _audit(self, **kw):
        kw["t_sim_min"] = round(getattr(self.r.t, "clock", 0) / 60, 2)
        kw["wall"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(self.log_path, "a") as f:
            f.write(json.dumps(kw) + "\n")

    def _reagent_use_ul(self) -> dict[str, float]:
        use: dict[str, float] = {}
        for s in self.p["steps"]:
            if s["op"] == "transfer":
                use[s["reagent"]] = use.get(s["reagent"], 0) + self._v(s["ul"]) * self.n
        return use

    def reagent_loads_ul(self) -> dict[str, float]:
        """Volume to load per reagent channel, as printed on the setup sheet (rounded up to 0.1 mL)."""
        dead = self.r.deck.lw["reservoir12"]["dead_ml"] * 1000
        return {reag: math.ceil((ul * 1.15 + dead) / 100) * 100 for reag, ul in self._reagent_use_ul().items()}

    def setup_sheet(self) -> str:
        """Reagent volumes to load (incl. 15 % overage + reservoir dead volume)."""
        use, loads = self._reagent_use_ul(), self.reagent_loads_ul()
        lines = ["Reservoir (S5) loading for %d samples:" % self.n]
        for reag, ul in use.items():
            ch = self.r.deck.reagent_ch[reag]
            lines.append(f"  ch{ch:<2} {reag:<10} load {loads[reag] / 1000:.1f} mL"
                         f"  (consumed {ul / 1000:.2f} mL)")
        return "\n".join(lines)

    # --------------------------------------------------------------------
    def run(self):
        r, d = self.r, self.r.deck
        self.r.t.gcode("HOME_ALL")
        for k, s in enumerate(self.p["steps"]):
            op = s["op"]
            self._audit(step=k, op=op, spec=s)
            log.info("step %02d %s", k, op)
            if hasattr(r.t, "on_step"):          # digital-twin transports show step context
                r.t.on_step(k, s, self.n)
            if op == "set_temp":
                r.set_temp(block=self._v(s.get("block")) if "block" in s else None,
                           cold=self._v(s.get("cold")) if "cold" in s else None)
            elif op == "wait_temp":
                r.wait_temp(**{k2: self._v(v) for k2, v in s.items() if k2 != "op"})
            elif op == "incubate":
                r.t.sleep(self._v(s["min"]) * 60)
            elif op == "user_check":
                if self.interactive:
                    input(f"\n>>> {s['msg']}\n    [Enter] to continue ")
            elif op == "magnet":
                r.magnet(s["engage"])
                if "min" in s:
                    r.t.sleep(self._v(s["min"]) * 60)
            elif op == "transfer":
                self._transfer(s)
            elif op == "mix":
                for i in range(self.n):
                    r.pick_tip(s["tips"])
                    r.travel(d.tube_top("thermomag", i))
                    r.mix(self._v(s["ul"]), s["cycles"], d.tube("thermomag", i, 3.0), s["lclass"])
                    r.drop_tip()
            elif op == "remove_supernatant":
                for i in range(self.n):
                    r.pick_tip(s["tips"])
                    r.travel(d.tube_top("thermomag", i))
                    # aspirate away from the bead pellet (magnet is on +Y side)
                    r.aspirate(self._v(s["ul"]), d.tube("thermomag", i, 1.0 + s.get("z_offset", 0), dy=-2.0),
                               s["lclass"])
                    r.travel(d.waste_trough())
                    r.dispense(None, d.waste_trough(), s["lclass"])
                    r.drop_tip()
            elif op == "transfer_eluate":
                for i in range(self.n):
                    r.pick_tip(s["tips"])
                    r.travel(d.tube_top("thermomag", i))
                    r.aspirate(self._v(s["ul"]), d.tube("thermomag", i, 0.8, dy=-2.0), s["lclass"])
                    r.travel(d.tube_top("cold_out", i))
                    r.dispense(None, d.tube("cold_out", i, 2.0), s["lclass"])
                    r.drop_tip()
                    self._audit(event="eluate", sample=self.samples[i]["sample_id"],
                                src=f"S2-{i + 1}", dst=f"S3-{i + 1}")
            else:
                raise ValueError(f"unknown op {op}")
        r.t.gcode("SAFE_SHUTDOWN")
        return {"tips_used": r.tips_used, "runtime_min": round(getattr(r.t, "clock", 0) / 60, 1)}

    def _transfer(self, s):
        r, d = self.r, self.r.deck
        ul = self._v(s["ul"]); reag = s["reagent"]; lc = s["lclass"]
        per_sample = s.get("new_tip", "per_sample") == "per_sample"
        for i in range(self.n):
            if per_sample or not r.has_tip:
                r.pick_tip(s["tips"])
            src = d.reservoir(reag)
            r.travel(src)
            if r.lc[lc].get("premix_cycles"):
                r.mix(r.lc[lc]["premix_ul"], r.lc[lc]["premix_cycles"], src, lc)
                r.plunger_home()
            if r.lc[lc].get("pre_wet") and r.plunger_mm == 0:
                r.mix(ul, 1, src, lc); r.plunger_home()
            r.aspirate(ul, src, lc)
            r.tip_dirty = False             # reagent-only so far
            r.travel(d.tube_top("thermomag", i))
            where = s.get("dispense_at", "top")
            if where == "top":              # free dispense ABOVE the liquid -> tip stays clean
                tgt = d.tube("thermomag", i, 30.0)
            elif where == "wall_away_from_magnet":
                tgt = d.tube("thermomag", i, 20.0, dy=-4.0)
            else:                            # 'pellet': aim at the bead pellet on the magnet wall
                tgt = d.tube("thermomag", i, 3.0, dy=3.0)
            r.dispense(None, tgt, lc)
            if where == "pellet":
                r.tip_dirty = True
            if per_sample or i == self.n - 1 or r.tip_dirty:
                r.drop_tip()
            self.reagent_use_ul[reag] = self.reagent_use_ul.get(reag, 0) + ul
