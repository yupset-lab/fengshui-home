"""Merge finished part GLBs into one project model using per-part transforms.

    blender -b -P tools/assemble_glb.py -- spec.json

spec.json:
{
  "out": "/abs/path/project.glb",
  "parts": [
    {"glb": "/abs/part-a.glb", "x": 0, "y": 0, "z": 0, "yaw": 0},
    {"glb": "/abs/part-b.glb", "x": 0, "y": 0, "z": 2.55, "yaw": 90}
  ]
}

All numbers are metres / degrees. X/Y are the solver's plan axes, Z is up.
"""
from __future__ import annotations

import json
import math
import os
import sys

import bpy
from mathutils import Matrix


def main() -> None:
    if "--" not in sys.argv:
        raise SystemExit("usage: blender -b -P assemble_glb.py -- spec.json")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if not args:
        raise SystemExit("missing spec.json")
    with open(args[0], encoding="utf-8") as f:
        spec = json.load(f)
    out = os.path.abspath(spec["out"])
    os.makedirs(os.path.dirname(out), exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    imported = 0
    for part in spec.get("parts", []):
        glb = part["glb"]
        if not os.path.isfile(glb):
            raise SystemExit(f"missing part GLB: {glb}")
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=glb)
        new = [o for o in bpy.context.scene.objects if o not in before]
        x, y, z = (float(part.get(k, 0.0)) for k in ("x", "y", "z"))
        yaw = math.radians(float(part.get("yaw", 0.0)))
        M = Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, "Z")
        for obj in new:
            if obj.parent is None:
                obj.matrix_world = M @ obj.matrix_world
        imported += 1

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise SystemExit("no meshes imported")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.scene.objects:
        if obj.type in {"MESH", "EMPTY"}:
            obj.hide_set(False)
            obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]

    bpy.ops.export_scene.gltf(
        filepath=out,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=True,
    )
    size = os.path.getsize(out)
    print(f"assembled {imported} parts -> {out} ({size / 1024:.0f} KB, {len(meshes)} meshes)", flush=True)


if __name__ == "__main__":
    main()
