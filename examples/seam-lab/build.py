"""Generate a self-contained two-bone weight-transfer exercise in Blender 4.5.

Run only in a fresh background Blender. See README for command line and units.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler

SIDES = 64
SEAM_RADIUS = 0.060
PEAK = 55.0
FRAMES = (1, 25, 49)


def surface(name, rgb, luminous=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = 0.47
    if luminous:
        shader.inputs["Emission Color"].default_value = mat.diffuse_color
        shader.inputs["Emission Strength"].default_value = 1.0
    return mat


def link(collection, data, name):
    ob = bpy.data.objects.new(name, data)
    collection.objects.link(ob)
    return ob


def skeleton(collection, tag, x):
    rig = link(collection, bpy.data.armatures.new(tag), tag + " rig")
    rig.location.x = x
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    base = rig.data.edit_bones.new("Base")
    base.head, base.tail = (0, 0, -0.20), (0, 0, 0)
    bend = rig.data.edit_bones.new("Bend")
    bend.head, bend.tail = base.tail, (0, 0, 0.20)
    bend.parent = base
    bend.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    rig.data.display_type = "STICK"
    pose = rig.pose.bones["Bend"]
    pose.rotation_mode = "XYZ"
    for frame, angle in zip(FRAMES, (0, PEAK, 0)):
        # Local Z is -Y in world space for these upright bones.
        pose.rotation_euler.z = -math.radians(angle)
        pose.keyframe_insert(data_path="rotation_euler", index=2, frame=frame)
    return rig


def panel(collection, rig, name, upper, mismatch, fabric, accent, trim):
    """Use independent open edge rings, with an identical ordering on both sides."""
    mesh = bpy.data.meshes.new(name)
    obj = link(collection, mesh, name)
    obj.parent = rig
    # Pairs are distance from the joint and outer radius, in meters.
    profile = [(0, SEAM_RADIUS), (.005, .0602), (.015, .0608), (.03, .0615),
               (.050, .062), (.075, .063), (.100, .061), (.14, .055),
               (.153, .053), (.156, .053), (.164, .052), (.168, .052),
               (.182, .050), (.192, .050), (.194, .049), (.194, .046)]
    verts, faces = [], []
    for d, radius in profile:
        z = d if upper else -d
        for j in range(SIDES):
            a = math.tau * j / SIDES
            verts.append((radius * math.cos(a), radius * math.sin(a), z))
    for i in range(len(profile) - 1):
        for j in range(SIDES):
            a = i * SIDES + j
            b = i * SIDES + (j + 1) % SIDES
            face = (a, b, b + SIDES, a + SIDES)
            faces.append(face if upper else face[::-1])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for mat in (fabric, accent, trim):
        mesh.materials.append(mat)
    for poly in mesh.polygons:
        row, col = divmod(poly.index, SIDES)
        poly.use_smooth = row < 13
        if row in (0, 9):
            poly.material_index = 1
        elif row in (8, 10, 12, 13, 14) or col in (36, 37, 38):
            poly.material_index = 2

    base = obj.vertex_groups.new(name="Base")
    bend = obj.vertex_groups.new(name="Bend")
    seam = obj.vertex_groups.new(name="Seam")  # selection only, no bone with this name
    seam.add(list(range(SIDES)), 1, "REPLACE")
    for i, (d, _) in enumerate(profile):
        t = min(d / .100, 1)
        w = .5 + (.5 if upper else -.5) * t
        if mismatch and upper:
            w = 1.0  # this entire panel follows Bend, including its first ring
        indices = list(range(i * SIDES, (i + 1) * SIDES))
        base.add(indices, 1 - w, "REPLACE")
        bend.add(indices, w, "REPLACE")
    obj.modifiers.new("Linear skinning", "ARMATURE").object = rig
    return obj


def label(collection, name, x, z, size, mat):
    font = bpy.data.curves.new(name, "FONT")
    font.body = name
    font.size = size
    font.align_x = "CENTER"
    font.align_y = "CENTER"
    font.materials.append(mat)
    ob = link(collection, font, name)
    ob.location = (x, 0, z)
    ob.rotation_euler.x = math.pi / 2


def presentation(scene, group):
    world = bpy.data.worlds.new("Ink")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (.012, .020, .039, 1)
    scene.world = world
    camera = link(group, bpy.data.cameras.new("Front"), "Front")
    camera.location = (0, -1.5, -.025)
    camera.rotation_euler.x = math.pi / 2
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = .94
    scene.camera = camera
    for name, xyz, power in [("Key", (-.55, -.60, .55), 12),
                             ("Fill", (.68, -.42, .24), 6),
                             ("Edge", (.16, .33, .36), 10)]:
        lamp = link(group, bpy.data.lights.new(name, "AREA"), name)
        lamp.location = xyz
        lamp.rotation_euler = (-lamp.location).to_track_quat("-Z", "Y").to_euler()
        lamp.data.energy = power
        lamp.data.size = .58
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 768, 464
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//preview.png"
    scene.render.use_stamp = False
    # Text metadata can still contain the path even with the visible stamp off.
    scene.render.use_stamp_filename = False
    scene.render.use_stamp_date = False
    for screen in bpy.data.screens:
        for area in screen.areas:
            # Startup screens can retain a local Documents path in the project.
            for editor in area.spaces:
                if editor.type == "FILE_BROWSER" and editor.params:
                    old = editor.params.directory
                    editor.params.directory = b"/" * max(2, len(old))
                    editor.params.directory = b"//"
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.color_type = "MATERIAL"
                space.region_3d.view_rotation = Euler((math.pi / 2, 0, 0)).to_quaternion()
                space.region_3d.view_perspective = "ORTHO"
                space.region_3d.view_distance = .77
                space.region_3d.view_location = (0, 0, -.025)


def build():
    scene = bpy.context.scene
    scene.name = "Seam Lab"
    scene.unit_settings.system = "METRIC"
    scene.frame_start, scene.frame_end = FRAMES[0], FRAMES[-1]
    for frame, title in zip(FRAMES, ("Rest", "Bend 55 deg", "Rest again")):
        scene.timeline_markers.new(title, frame=frame)
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)
    presentation(scene, studio)
    cloth = surface("Navy fabric", (.047, .113, .225))
    edge = surface("Woven trim", (.21, .34, .48))
    white = surface("Type", (.68, .8, .97), True)
    for x, tag, mismatch, rgb in [
        (-.28, "A", True, (.98, .20, .068)),
        (.15, "B", False, (.025, .77, .56)),
    ]:
        coll = bpy.data.collections.new(tag + (" - Mismatch" if mismatch else " - Matched"))
        scene.collection.children.link(coll)
        accent = surface(tag + " piping", rgb)
        ink = surface(tag + " title", rgb, True)
        rig = skeleton(coll, tag, x)
        for upper in (False, True):
            panel(coll, rig, tag + (" upper" if upper else " lower"),
                  upper, mismatch, cloth, accent, edge)
        label(studio, tag + ("   /   MISMATCH" if mismatch else "   /   MATCHED"),
              x + .055, -.234, .027, ink)
        label(studio, "Bend    50%   /   " + ("100%" if mismatch else "50%"),
              x + .055, -.269, .019, white)
    scene.frame_set(FRAMES[1])
    bpy.context.view_layer.objects.active = None
    return scene


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv:
        raise RuntimeError("Use a new --background --factory-startup session")
    if len(args) not in (1, 2):
        raise ValueError("Usage: -- output.blend [preview.png]")
    outputs = [Path(p).resolve() for p in args]
    for path, ext in zip(outputs, (".blend", ".png")):
        if path.exists() or path.suffix != ext:
            raise ValueError(f"Use a new {ext} path: {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = build()
    bpy.ops.wm.save_as_mainfile(filepath=str(outputs[0]), compress=True)
    if len(outputs) == 2:
        scene.render.filepath = str(outputs[1])
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
