"""Geometry shared by the Gazebo world builder (sim/build_world.py) and the runtime driver.

Frames
  deck-local mm  : deck.yaml / G-code X Y (pipette axis) and Z (cone bottom), origin = deck plate
                   front-left corner, z = 0 on the deck top surface.
  world m        : Gazebo world, origin = frame front-left-bottom corner (assembly.scad frame).
Numbers mirror cad/params.scad + cad/assembly.scad; keep them in sync if the CAD changes.
"""
from __future__ import annotations

EXT = 20.0                       # 2020 extrusion
FRAME_W, FRAME_D, FRAME_H = 560.0, 360.0, 520.0
DECK_Z, DECK_T = 80.0, 5.0
SBS_L, SBS_W = 127.76, 85.48

AXIS_TO_BEAM = 67.0              # X-beam front face sits 67 mm behind the pipette axis
TIP_LEN = 85.0                   # 1000 uL tip, collar top -> tip end (tip_reach 76 + 9 mm engage)
SEAL_Z0 = 64.0                   # syringe plunger seal height above cone bottom at plunger = 0
MAG_SPEED_MM_S = 10.0            # magnet carrier lift speed (NEMA17 + T8x2)
MAG_HOME_DZ = 8.0                # carrier underside above deck when lowered
FORK_PLATE_T = 4.0               # tip-stripper fork thickness (p06: plate at H..H+4)
HOME = (0.0, 0.0, 235.0)         # X Y Z after HOME_ALL (Z = cone bottom, top of travel)

# ---- model names (world builder and driver must agree) --------------------
GANTRY_Y, GANTRY_X, Z_STAGE, PLUNGER, MAGNET = "gantry_y", "gantry_x", "z_stage", "plunger", "magnet"
FLOWCELL, MK1D_LID, LIB_TUBE = "flowcell", "mk1d_lid", "library_tube"
WORLD = "autodna_nano"


def tip_name(kind: str, idx: int) -> str:
    return f"tip_{'w' if kind == 'wide' else 's'}_{idx:02d}"


def eluate_name(i: int) -> str:
    return f"eluate_{i + 1}"


def to_world(x: float, y: float, z: float) -> tuple[float, float, float]:
    """deck-local mm -> world m"""
    return ((x + EXT) / 1000.0, (y + EXT) / 1000.0, (z + DECK_Z) / 1000.0)


def world_mm(x: float, y: float, z: float) -> tuple[float, float, float]:
    """world mm (frame coordinates, as in assembly.scad) -> world m"""
    return (x / 1000.0, y / 1000.0, z / 1000.0)


def slot_origin(deck, module: str) -> tuple[float, float]:
    return deck._origin(module)


def magnet_home(deck) -> tuple[float, float, float]:
    ox, oy = slot_origin(deck, "thermomag")
    return (ox + SBS_L / 2, oy + SBS_W / 2, MAG_HOME_DZ)


def tip_chute(deck) -> tuple[float, float]:
    ox, oy = slot_origin(deck, "waste")
    return (ox + 32.0, oy + SBS_W / 2)


def tip_top_above_cone(deck) -> float:
    return TIP_LEN - deck.tip_reach


def gantry_poses(x: float, y: float, z_cone: float, plunger_mm: float) -> dict:
    """Model poses (x, y, z, roll, pitch, yaw) for machine position X Y Z + plunger."""
    ax, ay, cz = to_world(x, y, z_cone)
    return {
        GANTRY_Y: (0.0, ay + AXIS_TO_BEAM / 1000.0, 0.0, 0, 0, 0),
        GANTRY_X: (ax, ay, 0.0, 0, 0, 0),
        Z_STAGE: (ax, ay, cz, 0, 0, 0),
        PLUNGER: (ax, ay, cz + (SEAL_Z0 + plunger_mm) / 1000.0, 0, 0, 0),
    }


# ---- bench / MinION props (world mm) ---------------------------------------
BENCH_X0 = 600.0                                  # library-prep bench right of the frame
BENCH_TOP = 80.0
BENCH_RACK = [(655.0 + 20 * i, 105.0) for i in range(4)]
BENCH_LIB = (735.0, 105.0)
FLOWCELL_BENCH = (830.0, 200.0, BENCH_TOP + 3.0)
MK1D_ORIGIN = (445.0, 60.0)                       # deck-local cradle origin (assembly.scad)
MK1D = dict(W=55.0, D=125.0, H=13.0)


def mk1d_body_deck(deck=None) -> tuple[float, float, float]:
    """deck-local front-left-bottom corner of the Mk1D body (cradle + wall + clearance)."""
    return (MK1D_ORIGIN[0] + 3.6, MK1D_ORIGIN[1] + 3.6, 3.0)


def flowcell_seated_world() -> tuple[float, float, float]:
    bx, by, bz = mk1d_body_deck()
    return to_world(bx + MK1D["W"] / 2, by + MK1D["D"] / 2, bz + MK1D["H"] - 3.0)


def lid_hinge_world() -> tuple[float, float, float]:
    bx, by, bz = mk1d_body_deck()
    return to_world(bx + MK1D["W"] / 2, by + MK1D["D"], bz + MK1D["H"])
