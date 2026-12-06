"""
Generate a parametric table in Blender from a JSON spec and export it as GLB.

Run it either way:
    blender -b -P generate_table.py -- specs/dining_table.json out/dining_table.glb
    python generate_table.py specs/dining_table.json out/dining_table.glb   (with `pip install bpy`)

  -b   = background (headless, no window). This is how Blender runs on a server.
  -P   = run this Python script.
  --   = everything after this goes to OUR script, not to Blender.

What it builds: a tabletop (a box) plus 4 legs (boxes), joined into one mesh.

Key conventions (good things to say in the interview):
  - Blender works in METERS and is Z-UP. The spec can be in cm/in; we convert first.
  - The object's ORIGIN sits at floor level, centred under the table, so placing
    it in a room is just "put the origin on the floor at (x, y)".
  - The glTF exporter converts Z-up -> Y-up, because glTF (and Three.js) are Y-up.
    So in the GLB file: width = X, height = Y, depth = Z.
"""

import json
import sys
from pathlib import Path

import bpy  # must come first: with the pip `bpy` module, bmesh only exists after bpy loads
import bmesh
from mathutils import Matrix

UNIT_TO_METERS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}


# ---------------------------------------------------------------------------
# 1. Read and check the spec BEFORE touching Blender.
#    Failing early with a clear reason is cheaper than generating a broken model.
# ---------------------------------------------------------------------------

class SpecError(ValueError):
    """The spec itself is impossible; there's no point generating geometry."""


def load_spec(path: str) -> dict:
    spec = json.loads(Path(path).read_text())

    unit = spec.get("unit")
    if unit not in UNIT_TO_METERS:
        raise SpecError(f"unknown unit {unit!r}")
    k = UNIT_TO_METERS[unit]

    # Convert every length field to meters once, so the rest of the code
    # never has to think about units.
    fields = ["width", "depth", "height", "top_thickness", "leg_size", "leg_inset"]
    missing = [f for f in fields if f not in spec]
    if missing:
        raise SpecError(f"missing fields: {missing}")
    m = {f: float(spec[f]) * k for f in fields}

    # Sanity rules. Each one is a real-world constraint, not just a type check.
    if any(v <= 0 for f, v in m.items() if f != "leg_inset"):
        raise SpecError("all sizes must be positive")
    if m["top_thickness"] >= m["height"]:
        raise SpecError("top is thicker than the table is tall")
    # Two legs plus their insets must fit inside the width and depth,
    # otherwise the legs overlap each other.
    for side in ("width", "depth"):
        if 2 * (m["leg_size"] + m["leg_inset"]) >= m[side]:
            raise SpecError(f"legs don't fit along the {side}: legs would overlap")

    # Optional style. "square" is the default so older specs keep working.
    # For round legs, leg_size is the DIAMETER.
    leg_style = spec.get("leg_style", "square")
    if leg_style not in ("square", "round"):
        raise SpecError(f"unknown leg_style {leg_style!r} (use 'square' or 'round')")

    return {"id": spec.get("id", Path(path).stem), "unit": unit, "leg_style": leg_style, **m}


# ---------------------------------------------------------------------------
# 2. Geometry helpers
# ---------------------------------------------------------------------------

def add_box(bm: bmesh.types.BMesh, min_xyz, max_xyz) -> None:
    """Add an axis-aligned box to the bmesh, given two opposite corners.

    A box = 8 vertices + 6 quad faces. We build it by hand instead of using
    bpy.ops.mesh.primitive_cube_add because ops depend on UI context and are
    slow; working with bmesh directly is the reliable way in a pipeline.
    """
    (x0, y0, z0), (x1, y1, z1) = min_xyz, max_xyz
    v = [bm.verts.new(p) for p in [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),  # bottom 4
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),  # top 4
    ]]
    # Each face lists its vertices counter-clockwise as seen from OUTSIDE,
    # so the face normals point outward (wrong winding = inside-out model).
    for idx in [(0, 3, 2, 1), (4, 5, 6, 7),           # bottom, top
                (0, 1, 5, 4), (1, 2, 6, 5),           # front, right
                (2, 3, 7, 6), (3, 0, 4, 7)]:          # back, left
        bm.faces.new([v[i] for i in idx])


def add_cylinder(bm: bmesh.types.BMesh, centre_xy, radius, z0, z1, segments=16) -> None:
    """Add a vertical cylinder from height z0 to z1, centred at (x, y).

    bmesh has no "cylinder", but a cone whose two radii are equal IS a
    cylinder. create_cone builds it centred on the origin, so we pass a
    matrix that moves it into place.
    16 segments is a good balance: looks round at room scale, stays cheap
    (each leg is ~60 triangles).
    """
    height = z1 - z0
    x, y = centre_xy
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,             # close the top and bottom (watertight)
        segments=segments,
        radius1=radius,            # bottom radius
        radius2=radius,            # top radius (same -> cylinder)
        depth=height,
        # Move the cylinder's centre from (0, 0, 0) to the middle of the leg.
        matrix=Matrix.Translation((x, y, z0 + height / 2)),
    )


def build_table(s: dict) -> bpy.types.Object:
    w, d, h = s["width"], s["depth"], s["height"]
    t, leg, inset = s["top_thickness"], s["leg_size"], s["leg_inset"]

    bm = bmesh.new()

    # Tabletop: full width/depth, sitting on top of the legs.
    # Centred on X/Y (so origin is in the middle), from h - t up to h.
    add_box(bm, (-w / 2, -d / 2, h - t), (w / 2, d / 2, h))

    # Legs: one per corner. Each leg runs from the floor (z = 0) up to the
    # underside of the top. sx/sy = which corner (-1 or +1 on each axis).
    for sx in (-1, 1):
        for sy in (-1, 1):
            # Centre of this leg, pulled in from the edge by inset + half a leg.
            cx = sx * (w / 2 - inset - leg / 2)
            cy = sy * (d / 2 - inset - leg / 2)
            if s["leg_style"] == "round":
                add_cylinder(bm, (cx, cy), radius=leg / 2, z0=0.0, z1=h - t)
            else:
                add_box(bm,
                        (cx - leg / 2, cy - leg / 2, 0.0),
                        (cx + leg / 2, cy + leg / 2, h - t))

    # Make normals consistent, then write the bmesh into a real Mesh datablock.
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{s['id']}_mesh")
    bm.to_mesh(mesh)
    bm.free()

    # Simple UVs so the validator's "has UVs" check passes and textures can be
    # applied later. Smart UV Project needs edit mode, so we do it via an op
    # on the active object.
    obj = bpy.data.objects.new(s["id"], mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project()
    bpy.ops.object.mode_set(mode="OBJECT")

    # A basic PBR material (Principled BSDF is what glTF maps to).
    mat = bpy.data.materials.new(f"{s['id']}_wood")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.45, 0.30, 0.18, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.6
    obj.data.materials.append(mat)

    return obj


# ---------------------------------------------------------------------------
# 3. Main: empty scene -> build -> export
# ---------------------------------------------------------------------------

def main(spec_path: str, out_path: str) -> None:
    spec = load_spec(spec_path)

    # Start from an empty scene. The default scene has a cube, camera and light,
    # and they would end up in our GLB.
    bpy.ops.wm.read_factory_settings(use_empty=True)

    build_table(spec)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",   # single binary file: mesh + material together
        export_yup=True,       # convert Blender's Z-up to glTF's Y-up
        export_apply=True,     # apply modifiers/transforms so the file is "baked"
    )
    print(f"[generate] {spec['id']} -> {out_path}")


if __name__ == "__main__":
    # When run inside Blender, sys.argv contains Blender's own args too.
    # Everything after "--" is ours.
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if len(argv) != 2:
        sys.exit("usage: generate_table.py SPEC.json OUT.glb")
    try:
        main(*argv)
    except SpecError as e:
        # Exit code 2 = bad input (don't retry). Any other crash = maybe retry.
        print(f"[generate] SPEC ERROR: {e}", file=sys.stderr)
        sys.exit(2)
