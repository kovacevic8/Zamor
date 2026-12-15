"""Build frontend/public/models/anatomy.bin from BodyParts3D 4.0 (CC BY 4.0).

Run (from the repo root; the source OBJ files are not in the repo):
  uv run --no-project --with numpy --with trimesh --with fast-simplification --with scipy \
    python tools/anatomy/build_anatomy.py /path/to/bodyparts3d

`/path/to/bodyparts3d` holds the unpacked `isa_BP3D_4.0_obj_99` folder
(https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/). Output:
  frontend/public/models/anatomy.bin   three meshes: muscles and tendons (labelled per vertex), skeleton, skin
  tools/anatomy/structures.json        id, name, kind, region and volume of every structure (one side, cm3)

Viewer space: metres, y up from the floor, x to the figure's left, +z to the figure's front.
"""

from __future__ import annotations

import glob
import json
import os
import re
import struct
import sys

import fast_simplification
import numpy as np
import trimesh

sys.path.insert(0, os.path.dirname(__file__))
from procedural import build_procedural  # noqa: E402
from structures_spec import BONE_PATTERN, PROCEDURAL, STRUCTURES  # noqa: E402

FORMAT = "zamor-anatomy/1"
NOT_BONE = r"arter|vein|nerve|lobule|tibialis|fibularis|ulnar|scapular|scapulae|subscapularis|cuneiform cartilage|iliotibial|branch"
MUSCLE_TRIS_PER_M2 = 52_000  # triangle budget per square metre of muscle surface
MUSCLE_MIN_TRIS, MUSCLE_MAX_TRIS = 220, 3600
BONE_TRIS, SKIN_TRIS = 60_000, 26_000


def read_obj(path: str) -> tuple[str, np.ndarray, np.ndarray]:
    name, verts, faces = "", [], []
    with open(path) as fh:
        for line in fh:
            if line.startswith("v "):
                verts.append(line.split()[1:4])
            elif line.startswith("f "):
                faces.append([part.split("/")[0] for part in line.split()[1:4]])
            elif line.startswith("# English name"):
                name = line.split(":", 1)[1].strip()
    mesh = trimesh.Trimesh(np.asarray(verts, dtype=np.float64), np.asarray(faces, dtype=np.int64) - 1, process=True)
    return name, np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.faces, dtype=np.int64)


def split_side(name: str) -> tuple[str, str | None]:
    text, side = name.lower(), None
    for candidate in ("left", "right"):
        if re.search(rf"\b{candidate}\b", text):
            side = candidate
            text = re.sub(rf"\b{candidate}\b ?", "", text).strip()
    return re.sub(r"\s+", " ", text), side


def simplify(verts: np.ndarray, faces: np.ndarray, target_tris: int) -> tuple[np.ndarray, np.ndarray]:
    if len(faces) <= target_tris:
        return verts, faces
    out_v, out_f = fast_simplification.simplify(verts.astype(np.float32), faces.astype(np.int32), target_count=int(target_tris), agg=5)
    return np.asarray(out_v, dtype=np.float64), np.asarray(out_f, dtype=np.int64)


def concat(parts: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    verts, faces, offset = [], [], 0
    for v, f in parts:
        verts.append(v)
        faces.append(f + offset)
        offset += len(v)
    return np.vstack(verts), np.vstack(faces)


def volume_cm3(verts_mm: np.ndarray, faces: np.ndarray) -> float:
    mesh = trimesh.Trimesh(verts_mm, faces, process=False)
    if not mesh.is_watertight:
        trimesh.repair.fill_holes(mesh)
        trimesh.repair.fix_normals(mesh)
    return abs(float(mesh.volume)) / 1000.0


def pad4(buf: bytearray) -> None:
    buf.extend(b"\0" * (-len(buf) % 4))


def main() -> None:
    src = sys.argv[1]
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    elements: dict[tuple[str, str | None], list[tuple[np.ndarray, np.ndarray]]] = {}
    bones: list[tuple[np.ndarray, np.ndarray]] = []
    skin: tuple[np.ndarray, np.ndarray] | None = None
    wanted = {name for _, _, _, _, names in STRUCTURES for name in names}
    landmarks: dict[str, np.ndarray] = {}
    for path in sorted(glob.glob(os.path.join(src, "**", "*.obj"), recursive=True)):
        with open(path) as fh:
            head = fh.read(600)
        match = re.search(r"# English name : (.*)", head)
        if not match:
            continue
        raw = match.group(1).strip()
        base, side = split_side(raw)
        is_bone = bool(re.search(BONE_PATTERN, raw, re.I)) and not re.search(NOT_BONE, raw, re.I)
        if base in wanted and side:
            _, v, f = read_obj(path)
            elements.setdefault((base, side), []).append((v, f))
        elif is_bone:
            _, v, f = read_obj(path)
            bones.append((v, f))
            landmarks[raw.lower()] = v
        elif raw == "Skin":
            _, v, f = read_obj(path)
            skin = (v, f)
    assert skin is not None

    floor = float(min(v[:, 2].min() for v, _ in bones))

    def to_view(v_mm: np.ndarray) -> np.ndarray:
        return np.column_stack([v_mm[:, 0], v_mm[:, 2] - floor, -v_mm[:, 1]]) / 1000.0

    procedural = build_procedural(landmarks, skin, elements)

    bone_view = to_view(np.vstack([v for v, _ in bones]))

    def outward(c: np.ndarray) -> float:
        """Yaw (radians, 0 = front) from which a structure centred at `c` is best seen: away from the nearest bones."""
        near = bone_view[(np.abs(bone_view[:, 1] - c[1]) < 0.05) & (np.abs(bone_view[:, 0] - c[0]) < 0.13)]
        axis = near.mean(0) if len(near) else np.array([0.0, c[1], float(bone_view[:, 2].mean())])
        return float(np.arctan2(c[0] - axis[0], c[2] - axis[2]))

    order = sorted(range(len(STRUCTURES)), key=lambda i: (STRUCTURES[i][3], i))
    regions = sorted({s[3] for s in STRUCTURES})
    m_pos, m_idx, m_sid, m_side, meta = [], [], [], [], []
    v_off = i_off = 0
    for new_index, i in enumerate(order):
        sid, name, kind, region, names = STRUCTURES[i]
        entry = {"id": sid, "name": name, "kind": kind, "region": region, "sides": {}}
        volumes = []
        for side_index, side in enumerate(("left", "right")):
            if sid in PROCEDURAL:
                v_mm, f = procedural[sid][side]
                entry["drawn"] = True
            else:
                parts = [p for n in names for p in elements.get((n, side), [])]
                assert parts, (sid, side)
                v_mm, f = concat(parts)
            volumes.append(sum(volume_cm3(v, ff) for v, ff in ([(v_mm, f)] if sid in PROCEDURAL else parts)))
            area = float(trimesh.Trimesh(v_mm, f, process=False).area) / 1e6
            target = int(min(MUSCLE_MAX_TRIS, max(MUSCLE_MIN_TRIS, area * MUSCLE_TRIS_PER_M2)))
            v_mm, f = simplify(v_mm, f, target)
            v = to_view(v_mm)
            lo, hi = v.min(0), v.max(0)
            entry["sides"][side] = {
                "v": [v_off, len(v)], "i": [i_off, len(f) * 3],
                "c": [round(float(x), 4) for x in (lo + hi) / 2], "r": round(float(np.linalg.norm(hi - lo) / 2), 4),
                "o": round(outward((lo + hi) / 2), 3),
                "b": [round(float(x), 4) for x in (*lo, *hi)],
            }
            m_pos.append(v)
            m_idx.append(f + v_off)
            m_sid.append(np.full(len(v), new_index, dtype=np.uint8))
            m_side.append(np.full(len(v), side_index, dtype=np.uint8))
            v_off += len(v)
            i_off += len(f) * 3
        entry["volume_cm3"] = round(float(np.mean(volumes)), 1)
        meta.append(entry)

    bone_v, bone_f = concat([simplify(v, f, max(60, int(len(f) * BONE_TRIS / sum(len(ff) for _, ff in bones)))) for v, f in bones])
    # The skin outline carries no genital shape: that part of the source surface is flattened into the pubic plane.
    skin_src = skin[0].copy()
    groin = (np.abs(skin_src[:, 0]) < 34) & (skin_src[:, 2] > 675) & (skin_src[:, 2] < 792) & (skin_src[:, 1] < -158)
    skin_src[groin, 1] = -158.0
    skin_src[groin, 2] = np.maximum(skin_src[groin, 2], 770.0)
    hanging = (np.abs(skin_src[:, 0]) < 30) & (skin_src[:, 2] > 672) & (skin_src[:, 2] < 770)
    skin_src[hanging, 2] = 770.0
    skin_src[hanging, 1] = np.maximum(skin_src[hanging, 1], -158.0)
    skin_v, skin_f = simplify(skin_src, skin[1], SKIN_TRIS)

    meshes = {
        "muscle": (np.vstack(m_pos), np.vstack(m_idx)),
        "bone": (to_view(bone_v), bone_f),
        "skin": (to_view(skin_v), skin_f),
    }
    allv = np.vstack([v for v, _ in meshes.values()])
    lo, hi = allv.min(0), allv.max(0)
    centre_x = 0.0
    header = {
        "format": FORMAT,
        "source": "BodyParts3D 4.0, (c) The Database Center for Life Science, CC BY 4.0; simplified, relabelled; structures marked drawn were added by Zamor",
        "stature_m": round(float(meshes["skin"][0][:, 1].max()), 3),
        "min": [float(x) for x in lo], "max": [float(x) for x in hi],
        "regions": regions, "structures": meta, "meshes": {},
    }
    body = bytearray()
    for key, (v, f) in meshes.items():
        q = np.round((v - lo) / (hi - lo) * 65535).astype(np.uint16)
        start = len(body)
        body.extend(q.tobytes())
        pad4(body)
        idx_start = len(body)
        body.extend(f.astype(np.uint32).tobytes())
        info = {"vertices": len(v), "indices": int(f.size), "pos": start, "idx": idx_start}
        if key == "muscle":
            info["sid"] = len(body)
            body.extend(np.concatenate(m_sid).tobytes())
            pad4(body)
            info["side"] = len(body)
            body.extend(np.concatenate(m_side).tobytes())
            pad4(body)
        header["meshes"][key] = info
    del centre_x
    head = bytearray(json.dumps(header, separators=(",", ":")).encode())
    pad4(head)
    out = os.path.join(root, "frontend", "public", "models", "anatomy.bin")
    with open(out, "wb") as fh:
        fh.write(struct.pack("<I", len(head)))
        fh.write(head)
        fh.write(body)
    with open(os.path.join(os.path.dirname(__file__), "structures.json"), "w") as fh:
        json.dump([{k: e[k] for k in ("id", "name", "kind", "region", "volume_cm3")} | ({"drawn": True} if e.get("drawn") else {}) for e in meta], fh, indent=1)
    print(f"{out}: {os.path.getsize(out) / 1e6:.2f} MB; " + ", ".join(f"{k} {i['vertices']}v {i['indices'] // 3}t" for k, i in header["meshes"].items()))
    for e in meta:
        print(f"{e['region']:15s} {e['id']:34s} {e['volume_cm3']:8.1f} cm3  {e['sides']['left']['i'][1] // 3:5d} tris")


if __name__ == "__main__":
    main()
