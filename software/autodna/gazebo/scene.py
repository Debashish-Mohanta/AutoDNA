"""Thin gz-transport client: set model poses, draw markers, publish a status string."""
from __future__ import annotations
import math, time
from . import geometry as G

try:
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    from gz.msgs10.boolean_pb2 import Boolean
    from gz.msgs10.marker_pb2 import Marker
    from gz.msgs10.marker_v_pb2 import Marker_V
    from gz.msgs10.stringmsg_pb2 import StringMsg
except ImportError as e:                       # pragma: no cover
    raise ImportError("Gazebo Harmonic Python bindings not found (python3-gz-transport13, "
                      "python3-gz-msgs10). Run inside WSL/Ubuntu after sim/setup_wsl.sh.") from e

NS = "autodna"
HIDDEN = (0.0, 0.0, -1.0)                      # park position for markers that should not show


def _quat(r, p, y):
    cy, sy, cp, sp, cr, sr = (math.cos(y / 2), math.sin(y / 2), math.cos(p / 2), math.sin(p / 2),
                              math.cos(r / 2), math.sin(r / 2))
    return (cr * cp * cy + sr * sp * sy, sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy, cr * cp * sy - sr * sp * cy)


class Scene:
    def __init__(self, world: str = G.WORLD, wait_s: float = 60.0):
        self.node = Node()
        self.world = world
        self.svc_pose = f"/world/{world}/set_pose_vector"
        t0 = time.monotonic()
        while self.svc_pose not in self.node.service_list():
            if time.monotonic() - t0 > wait_s:
                raise RuntimeError(f"Gazebo world '{world}' is not running (no {self.svc_pose}). "
                                   "Start it with: bash sim/run_gazebo.sh   (or gz sim -r sim/worlds/autodna_nano.sdf)")
            time.sleep(0.25)
        self.status_pub = self.node.advertise("/autodna/status", StringMsg)
        self._markers_ok, self._last_probe = False, -1e9
        self._sent: dict[int, tuple] = {}

    # ------------------------------------------------------------------
    def set_poses(self, poses: dict):
        if not poses:
            return
        req = Pose_V()
        for name, p in poses.items():
            q = req.pose.add()
            q.name = name
            q.position.x, q.position.y, q.position.z = p[0], p[1], p[2]
            w, x, y, z = _quat(*(p[3:6] if len(p) >= 6 else (0, 0, 0)))
            q.orientation.w, q.orientation.x, q.orientation.y, q.orientation.z = w, x, y, z
        self.node.request(self.svc_pose, req, Pose_V, Boolean, 2000)

    def status(self, text: str):
        m = StringMsg()
        m.data = text
        self.status_pub.publish(m)

    # ------------------------------------------------------------------
    def markers_available(self) -> bool:
        """MarkerManager lives in the GUI; probe for it every few seconds."""
        now = time.monotonic()
        if now - self._last_probe > 3.0:
            self._last_probe = now
            ok = "/marker_array" in self.node.service_list()
            if ok and not self._markers_ok:
                self._sent.clear()                  # GUI (re)appeared: resend everything
            self._markers_ok = ok
        return self._markers_ok

    def markers(self, specs: list[dict], force: bool = False):
        """spec: {id, type: 'cylinder'|'box'|'sphere'|'ellipsoid', pos (m), scale (m), rgba, rpy?}"""
        if not self.markers_available():
            return
        batch = Marker_V()
        for s in specs:
            key = (s["type"], tuple(round(v, 4) for v in s["pos"]), tuple(round(v, 4) for v in s["scale"]),
                   tuple(round(v, 2) for v in s["rgba"]))
            if not force and self._sent.get(s["id"]) == key:
                continue
            self._sent[s["id"]] = key
            m = batch.marker.add()
            m.ns, m.id, m.action = NS, s["id"], Marker.ADD_MODIFY
            m.type = {"cylinder": Marker.CYLINDER, "box": Marker.BOX, "sphere": Marker.SPHERE,
                      "ellipsoid": Marker.ELLIPSOID}[s["type"]]
            m.pose.position.x, m.pose.position.y, m.pose.position.z = s["pos"]
            w, x, y, z = _quat(*s.get("rpy", (0, 0, 0)))
            m.pose.orientation.w, m.pose.orientation.x, m.pose.orientation.y, m.pose.orientation.z = w, x, y, z
            m.scale.x, m.scale.y, m.scale.z = s["scale"]
            r, g, b, a = s["rgba"]
            for col, k in ((m.material.ambient, 0.6), (m.material.diffuse, 1.0)):
                col.r, col.g, col.b, col.a = r * k, g * k, b * k, a
            if s.get("glow"):                          # True = full glow, float = partial
                k = 1.0 if s["glow"] is True else float(s["glow"])
                m.material.emissive.r, m.material.emissive.g, m.material.emissive.b = r * k, g * k, b * k
                m.material.emissive.a = 1
        if batch.marker:
            self.node.request("/marker_array", batch, Marker_V, Boolean, 500)

    def clear_markers(self):
        if not self.markers_available():
            return
        m = Marker()
        m.ns, m.action = NS, Marker.DELETE_ALL
        self.node.request("/marker", m, Marker, Boolean, 500)
        self._sent.clear()
