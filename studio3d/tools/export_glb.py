"""Export the visible reconstruction as a single binary glTF (.glb).

Run inside background Blender after the scene has been built and saved:

    blender -b output/scene.blend -P tools/export_glb.py -- output/scene.glb

The .blend is left untouched. Curves and modifiers are converted/applied in
memory only, so the exported file can be viewed directly in the studio's
three.js viewer (and opened in any glTF viewer).
"""
from __future__ import annotations

import os
import sys

import bpy


def main() -> None:
    if "--" not in sys.argv:
        raise SystemExit("usage: blender -b scene.blend -P export_glb.py -- scene.glb")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if not args:
        raise SystemExit("missing output .glb path")
    out = os.path.abspath(args[0])
    os.makedirs(os.path.dirname(out), exist_ok=True)

    # Evaluate a temporary copy of the scene state: hide helper objects that
    # start with "_" and drop camera/light helpers from the export.
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    # Curves exported through glTF are more reliable when converted to meshes.
    for obj in list(bpy.context.scene.objects):
        if obj.type in {"CURVE", "SURFACE", "FONT"} and not obj.hide_render:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            try:
                bpy.ops.object.convert(target="MESH")
            except Exception as exc:  # pragma: no cover - defensive for odd scenes
                print("WARN could not convert", obj.name, exc, flush=True)

    bpy.ops.object.select_all(action="DESELECT")
    exported = []
    for obj in bpy.context.scene.objects:
        if obj.type not in {"MESH", "EMPTY"}:
            continue
        if obj.hide_render or obj.name.startswith("_"):
            continue
        obj.hide_set(False)
        obj.select_set(True)
        exported.append(obj)

    if not any(o.type == "MESH" for o in exported):
        raise SystemExit("nothing to export: scene has no visible mesh objects")

    bpy.context.view_layer.objects.active = next(o for o in exported if o.type == "MESH")

    # Blender 4.2+/5.x option names. Try the full set first, then fall back to
    # the minimal set if this Blender build rejects one of the optional flags.
    full = dict(
        filepath=out,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_skins=False,
        export_morph=False,
        export_extras=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_image_format="AUTO",
    )
    try:
        bpy.ops.export_scene.gltf(**full)
    except TypeError as exc:
        print("WARN glTF option fallback:", exc, flush=True)
        slim = {k: v for k, v in full.items() if k in {"filepath", "export_format", "use_selection", "export_apply", "export_yup", "export_cameras", "export_lights", "export_animations", "export_extras", "export_materials"}}
        bpy.ops.export_scene.gltf(**slim)

    size = os.path.getsize(out)
    if size < 100:
        raise SystemExit(f"export produced an empty file: {out}")
    tris = sum(len(o.data.polygons) for o in exported if o.type == "MESH")
    print(f"GLB exported: {out} ({size / 1024:.0f} KB, {len(exported)} objects, {tris} faces)", flush=True)


if __name__ == "__main__":
    main()
