"""Structures BodyParts3D 4.0 does not contain, drawn by Zamor from landmarks of the same model.

Latissimus dorsi, rectus abdominis and the plantar fascia are thin slabs laid just under the skin
(found by ray casting); the patellar and quadriceps tendons are flat bands between bone landmarks.
They are approximate shapes, marked `drawn` in the model header and in structures.json.
Source coordinates: millimetres, +x = the figure's left, -y = front, +z = up.
"""

from __future__ import annotations

import numpy as np
import trimesh

Mesh = tuple[np.ndarray, np.ndarray]


def _slab(outer: np.ndarray, inner: np.ndarray, mask: np.ndarray) -> Mesh:
    """A closed slab between two (H, W, 3) grids of points, over the cells where `mask` (H-1, W-1) is true."""
    h, w, _ = outer.shape
    verts = np.vstack([outer.reshape(-1, 3), inner.reshape(-1, 3)])
    n = h * w
    faces: list[list[int]] = []
    edges: dict[tuple[int, int], int] = {}
    for r in range(h - 1):
        for c in range(w - 1):
            if not mask[r, c]:
                continue
            a, b, d, e = r * w + c, r * w + c + 1, (r + 1) * w + c, (r + 1) * w + c + 1
            faces += [[a, b, e], [a, e, d], [a + n, e + n, b + n], [a + n, d + n, e + n]]
            for u, v in ((a, b), (b, e), (e, d), (d, a)):
                edges[(u, v)] = edges.get((u, v), 0) + 1
    for (u, v), _count in edges.items():
        if (v, u) not in edges:  # a boundary edge: close the rim
            faces += [[u, u + n, v + n], [u, v + n, v]]
    mesh = trimesh.Trimesh(verts, np.asarray(faces), process=True)
    mesh.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(mesh)
    trimesh.smoothing.filter_taubin(mesh, lamb=0.5, nu=-0.53, iterations=6)
    return np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.faces, dtype=np.int64)


def _band(path: np.ndarray, widths: np.ndarray, thick: float, across: np.ndarray, segments: int = 10) -> Mesh:
    """A flat band (elliptical section) along `path`; `across` is the direction of its width."""
    rings = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        t /= np.linalg.norm(t)
        side = across - t * float(across @ t)
        side /= np.linalg.norm(side)
        up = np.cross(t, side)
        ang = np.linspace(0, 2 * np.pi, segments, endpoint=False)
        rings.append(p + np.outer(np.cos(ang) * widths[i] / 2, side) + np.outer(np.sin(ang) * thick / 2, up))
    verts = np.vstack(rings + [path[:1], path[-1:]])
    faces = []
    for i in range(len(path) - 1):
        for j in range(segments):
            a, b = i * segments + j, i * segments + (j + 1) % segments
            faces += [[a, b, b + segments], [a, b + segments, a + segments]]
    first, last = len(path) * segments, len(path) * segments + 1
    for j in range(segments):
        faces += [[first, (j + 1) % segments, j], [last, (len(path) - 1) * segments + j, (len(path) - 1) * segments + (j + 1) % segments]]
    mesh = trimesh.Trimesh(verts, np.asarray(faces), process=True)
    trimesh.repair.fix_normals(mesh)
    return np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.faces, dtype=np.int64)


def _first_hit(mesh: trimesh.Trimesh, origins: np.ndarray, dirs: np.ndarray) -> np.ndarray:
    """Distance along each ray to its first hit (nan where it misses)."""
    loc, ray, _ = mesh.ray.intersects_location(origins, dirs, multiple_hits=True)
    dist = np.full(len(origins), np.nan)
    d = np.einsum("ij,ij->i", loc - origins[ray], dirs[ray])
    for r, x in zip(ray, d, strict=True):
        if x > 1e-6 and not (x >= dist[r]):
            dist[r] = x
    return dist


def _inside(poly: np.ndarray, pts: np.ndarray) -> np.ndarray:
    x, y = pts[:, 0], pts[:, 1]
    inside = np.zeros(len(pts), dtype=bool)
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi, xj, yj = *poly[i], *poly[j]
        hit = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi)
        inside ^= hit
        j = i
    return inside


def _cells(mask_pts: np.ndarray, h: int, w: int, valid: np.ndarray) -> np.ndarray:
    m = (mask_pts & valid).reshape(h, w)
    return m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]


def _fill(grid: np.ndarray) -> np.ndarray:
    """Replace nan depths by the nearest valid value in the row, so masked-out corners stay finite."""
    out = grid.copy()
    for row in out:
        ok = ~np.isnan(row)
        if ok.any():
            row[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), row[ok])
        else:
            row[:] = 0.0
    return out


def build_procedural(landmarks: dict[str, np.ndarray], skin: Mesh, elements: dict) -> dict[str, dict[str, Mesh]]:
    skin_mesh = trimesh.Trimesh(*skin, process=False)
    out: dict[str, dict[str, Mesh]] = {k: {} for k in ("latissimus_dorsi", "rectus_abdominis", "patellar_tendon", "quadriceps_tendon", "plantar_fascia")}
    xiphoid_z = float(landmarks["xiphoid process"][:, 2].max())
    for side, sx in (("left", 1.0), ("right", -1.0)):
        hip = landmarks[f"{side} hip bone"]
        crest_z = float(hip[:, 2].max())
        pubis_z = float(hip[np.abs(hip[:, 0]) < 25][:, 2].mean())

        # --- Rectus abdominis: a strap from the lower ribs to the pubis, in front of the oblique's sheet.
        obl = trimesh.util.concatenate([trimesh.Trimesh(v, f, process=False) for v, f in elements[("external oblique", side)]])
        top_z = xiphoid_z + 14
        xs, zs = np.linspace(5, 78, 22), np.linspace(pubis_z - 4, top_z, 84)
        gx, gz = np.meshgrid(xs, zs)
        origins = np.column_stack([sx * gx.ravel(), np.full(gx.size, -500.0), gz.ravel()])
        dirs = np.tile([0.0, 1.0, 0.0], (gx.size, 1))
        d_skin, d_obl = _first_hit(skin_mesh, origins, dirs), _first_hit(obl, origins, dirs)
        t = (gz.ravel() - pubis_z) / (top_z - pubis_z)
        half = 30 + 40 * np.clip(t * 1.6, 0, 1)  # narrow at the pubis, wide at the ribs
        mask = (gx.ravel() <= 5 + half) & ~np.isnan(d_skin)
        d_obl = _fill(d_obl.reshape(gx.shape)).ravel()
        front = np.maximum(np.minimum(d_obl, d_skin + 16.0) - 4.5, d_skin - 1.0)  # in front of the oblique's sheet, at the skin
        # Three tendinous bands and a soft edge give the strap its familiar segments.
        bands = np.min(np.abs(gz.ravel()[:, None] - (pubis_z + (top_z - pubis_z) * np.array([0.46, 0.64, 0.82]))[None, :]), axis=1)
        bulge = np.clip(bands / 9.0, 0, 1) * np.clip((gx.ravel() - 5) / 9.0, 0, 1) * np.clip((5 + half - gx.ravel()) / 12.0, 0, 1)
        front = _fill((front + 2.4 * (1 - bulge)).reshape(gx.shape))
        outer = np.dstack([sx * gx, -500.0 + front, gz])
        inner = outer + np.array([0.0, 6.5, 0.0])
        out["rectus_abdominis"][side] = _slab(outer, inner, _cells(mask, *gx.shape, np.ones(gx.size, bool)))

        # --- Latissimus dorsi: a sheet under the skin of the back and flank, from the spine and the
        # iliac crest up to the armpit. Parameters: angle round the trunk (0 = spine) and height.
        axis_y = -95.0
        th, zz = np.radians(np.linspace(1, 112, 56)), np.linspace(crest_z - 12, crest_z + 345, 60)
        gt, gz2 = np.meshgrid(th, zz)
        dirs = np.column_stack([sx * np.sin(gt.ravel()), np.cos(gt.ravel()), np.zeros(gt.size)])
        origins = np.column_stack([np.zeros(gt.size), np.full(gt.size, axis_y), gz2.ravel()])
        d = _first_hit(skin_mesh, origins, dirs)
        deg, rel = np.degrees(gt.ravel()), gz2.ravel() - crest_z
        poly = np.array([[1.5, 150], [1.5, 2], [30, -8], [66, 6], [84, 150], [104, 300], [92, 338], [62, 262], [34, 232]])
        mask = _inside(poly, np.column_stack([deg, rel])) & ~np.isnan(d) & (d < 230)
        depth = _fill(d.reshape(gt.shape))
        pts = lambda inset: origins.reshape(*gt.shape, 3) + dirs.reshape(*gt.shape, 3) * (depth - inset)[..., None]  # noqa: E731
        out["latissimus_dorsi"][side] = _slab(pts(7.0), pts(12.5), _cells(mask, *gt.shape, np.ones(gt.size, bool)))

        # --- Patellar tendon: lower pole of the kneecap to the tibial tuberosity.
        patella, tibia = landmarks[f"{side} patella"], landmarks[f"{side} tibia"]
        pole = patella[patella[:, 2] < patella[:, 2].min() + 5].mean(0)
        upper = tibia[tibia[:, 2] > tibia[:, 2].max() - 75]
        tuber = upper[upper[:, 1] < upper[:, 1].min() + 3].mean(0)
        across = np.array([1.0, 0.0, 0.0])
        fwd = np.array([0.0, -4.5, 0.0])
        path = np.linspace(pole + fwd + [0, 0, 6], tuber + fwd * 0.6 - [0, 0, 6], 7)
        out["patellar_tendon"][side] = _band(path, np.linspace(30, 23, 7), 6.0, across)

        # --- Quadriceps tendon: upper pole of the kneecap up into the quadriceps.
        top = patella[patella[:, 2] > patella[:, 2].max() - 5].mean(0)
        rf = np.vstack([v for v, _ in elements[("rectus femoris", side)]])
        ring = rf[(rf[:, 2] > top[2] + 44) & (rf[:, 2] < top[2] + 60)]
        above = np.array([ring[:, 0].mean(), ring[:, 1].min(), top[2] + 52])
        path = np.linspace(top + fwd - [0, 0, 5], above + [0, -2.5, 0], 7)
        out["quadriceps_tendon"][side] = _band(path, np.linspace(32, 38, 7), 6.0, across)

        # --- Plantar fascia: heel to the balls of the toes, just above the skin of the sole.
        heel = landmarks[f"{side} calcaneus"]
        heel_pt = heel[heel[:, 2] < heel[:, 2].min() + 6].mean(0)
        heads = []
        for nth in ("first", "second", "third", "fourth", "fifth"):
            m = landmarks[f"{side} {nth} metatarsal bone"]
            heads.append(m[m[:, 1] < m[:, 1].min() + 6].mean(0))
        heads_arr = np.asarray(heads)
        us, vs = np.linspace(0, 1, 26), np.linspace(0, 1, 9)
        gu, gv = np.meshgrid(us, vs, indexing="ij")
        far = heads_arr[0][None, None, :] + (heads_arr[-1] - heads_arr[0])[None, None, :] * gv[..., None]
        near = heel_pt + (gv[..., None] - 0.5) * np.array([sx * 22.0, 0.0, 0.0])
        grid = near + (far - near) * gu[..., None]
        origins = grid.reshape(-1, 3) + [0, 0, 60.0]
        dz = _first_hit(skin_mesh, origins, np.tile([0.0, 0.0, -1.0], (len(origins), 1)))
        # the first hit from above may be the top of the foot: take the sole as the lowest skin near each point
        sole = np.full(len(origins), np.nan)
        loc, ray, _ = skin_mesh.ray.intersects_location(origins, np.tile([0.0, 0.0, -1.0], (len(origins), 1)), multiple_hits=True)
        for r, p in zip(ray, loc, strict=True):
            if not (p[2] >= sole[r]):
                sole[r] = p[2]
        del dz
        sole = _fill(sole.reshape(gu.shape))
        outer = np.dstack([grid[..., 0], grid[..., 1], sole + 3.0])
        inner = outer + np.array([0.0, 0.0, 3.2])
        out["plantar_fascia"][side] = _slab(outer, inner, np.ones((gu.shape[0] - 1, gu.shape[1] - 1), bool))
    return out
