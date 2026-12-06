"""
Validate a generated GLB against its spec and write an inspectable JSON report.

    python validate_asset.py specs/dining_table.json out/dining_table.glb

"Inspectable failures" (from the job description) means a failure says
WHAT check failed, WHAT was expected, WHAT we got, and HOW to fix it,
not just "invalid model".

Checks:
  1. dimensions   - bounding box matches the spec within a tolerance
  2. origin       - model sits on the floor (min Y = 0) and is centred
  3. polycount    - triangle count under a budget (web/real-time performance)
  4. uvs          - texture coordinates exist (needed to apply materials)
  5. degenerate   - no zero-area triangles (they break shading and physics)
  6. winding      - every closed part has normals pointing outward
  7. leg_contact  - (tables only) every leg reaches the floor AND the top,
                    so nothing floats and nothing pokes through

Axis reminder: glTF is Y-up, so width = X, HEIGHT = Y, depth = Z.
"""

import json
import sys
from pathlib import Path

import numpy as np
import trimesh

UNIT_TO_METERS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}

TOLERANCE_M = 0.005        # 5 mm: tighter than any real product listing
TRIANGLE_BUDGET = 20_000   # generous for a table; a real budget comes from the product team


def check(name, ok, expected, actual, fix=""):
    """One check result. Same shape for every check, so a dashboard or a
    human reviewer can read any failure the same way."""
    return {"check": name, "passed": bool(ok), "expected": expected,
            "actual": actual, "fix": "" if ok else fix}


def validate(spec_path: str, glb_path: str) -> dict:
    spec = json.loads(Path(spec_path).read_text())
    k = UNIT_TO_METERS[spec["unit"]]
    expected = np.array([spec["width"], spec["height"], spec["depth"]]) * k  # X, Y, Z

    # force="mesh" merges every object in the file into one mesh, which is
    # what we want for whole-object checks like the bounding box.
    mesh = trimesh.load(glb_path, force="mesh")

    lo, hi = mesh.bounds            # two corners of the axis-aligned bounding box
    size = hi - lo                  # [width, height, depth] in meters
    results = []

    # 1. Dimensions -------------------------------------------------------
    diff = np.abs(size - expected)
    results.append(check(
        "dimensions",
        np.all(diff <= TOLERANCE_M),
        {"w,h,d (m)": expected.round(4).tolist(), "tolerance_m": TOLERANCE_M},
        {"w,h,d (m)": size.round(4).tolist()},
        fix="Check the spec's unit (cm vs in is the classic bug) and that "
            "transforms were applied before export.",
    ))

    # 2. Origin: on the floor, centred on X and Z --------------------------
    centre_xz = ((lo + hi) / 2)[[0, 2]]
    on_floor = abs(lo[1]) <= TOLERANCE_M
    centred = np.all(np.abs(centre_xz) <= TOLERANCE_M)
    results.append(check(
        "origin",
        on_floor and centred,
        {"min_y": 0.0, "centre_xz": [0.0, 0.0]},
        {"min_y": round(float(lo[1]), 4), "centre_xz": centre_xz.round(4).tolist()},
        fix="Move the origin to the floor at the centre of the footprint, "
            "so the model can be placed in a room without offsets.",
    ))

    # 3. Polycount ---------------------------------------------------------
    tris = len(mesh.faces)          # trimesh triangulates on load
    results.append(check(
        "polycount", tris <= TRIANGLE_BUDGET,
        {"max_triangles": TRIANGLE_BUDGET}, {"triangles": tris},
        fix="Decimate the mesh or remove hidden detail.",
    ))

    # 4. UVs -----------------------------------------------------------------
    uv = getattr(mesh.visual, "uv", None)
    results.append(check(
        "uvs", uv is not None and len(uv) == len(mesh.vertices),
        "one UV per vertex", "present" if uv is not None else "missing",
        fix="Unwrap the mesh (e.g. Smart UV Project) before export.",
    ))

    # 5. Degenerate (zero-area) triangles ----------------------------------
    degenerate = int(np.sum(mesh.area_faces < 1e-12))
    results.append(check(
        "degenerate_faces", degenerate == 0, 0, degenerate,
        fix="Merge duplicate vertices / remove zero-area faces.",
    ))

    # 6. Winding: each separate part (tabletop, each leg) should be a closed
    #    shell with outward normals, which gives it a POSITIVE volume.
    #    A part with negative volume is inside-out.
    #    merge_vertices first: the exporter splits vertices along UV seams,
    #    which makes a closed box look "open" until they're welded back.
    welded = mesh.copy()
    welded.merge_vertices(merge_tex=True, merge_norm=True)
    parts = welded.split(only_watertight=False)
    bad = [i for i, p in enumerate(parts) if not p.is_watertight or p.volume <= 0]
    results.append(check(
        "winding", not bad,
        {"parts": len(parts), "inside_out_or_open": 0},
        {"parts": len(parts), "inside_out_or_open": len(bad)},
        fix="Recalculate normals outward (Blender: Mesh > Normals > Recalculate Outside).",
    ))

    # 7. Leg contact (tables only) ---------------------------------------
    #    The tallest part is the top. Every other part is a leg, and a leg
    #    must go from the floor (min Y = 0) to the underside of the top
    #    (max Y = top's min Y). This catches floating legs, legs that are
    #    too short, and legs that poke through the tabletop.
    if spec.get("type") == "table" and len(parts) > 1:
        top = max(parts, key=lambda p: p.bounds[1][1])        # highest max-Y
        top_underside = top.bounds[0][1]
        bad_legs = []
        for i, p in enumerate(parts):
            if p is top:
                continue
            leg_lo, leg_hi = p.bounds[0][1], p.bounds[1][1]
            if abs(leg_lo) > TOLERANCE_M or abs(leg_hi - top_underside) > TOLERANCE_M:
                bad_legs.append({"part": i, "bottom_y": round(float(leg_lo), 4),
                                 "top_y": round(float(leg_hi), 4)})
        results.append(check(
            "leg_contact", not bad_legs,
            {"legs_from_y": 0.0, "legs_to_y": round(float(top_underside), 4)},
            {"legs": len(parts) - 1, "bad": bad_legs},
            fix="Leg height must equal table height minus top thickness, "
                "starting at the floor.",
        ))

    return {
        "asset": Path(glb_path).name,
        "spec": spec.get("id"),
        "passed": all(r["passed"] for r in results),
        "checks": results,
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: validate_asset.py SPEC.json ASSET.glb")
    report = validate(*sys.argv[1:])
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["passed"] else 1)
