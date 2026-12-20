"""Measure corresponding vertices in the generated scene, before and after bending."""
from math import radians, sin

import bpy


def ring_indices(obj):
    group = obj.vertex_groups["Seam"].index
    indices = [v.index for v in obj.data.vertices
               if any(g.group == group and g.weight > .99 for g in v.groups)]
    if len(indices) != 64:
        raise ValueError(f"{obj.name}: expected the original 64-point seam")
    return indices


def positions(obj, indices, depsgraph):
    # Both template pieces have matching vertex order. No topology modifier is active.
    evaluated = obj.evaluated_get(depsgraph)
    if len(evaluated.data.vertices) != len(obj.data.vertices):
        raise ValueError("Topology changed. Rebuild the correspondence first.")
    return [evaluated.matrix_world @ evaluated.data.vertices[i].co for i in indices]


def measure():
    scene = bpy.context.scene
    original = scene.frame_current
    rings = {}
    for tag in ("A", "B"):
        parts = [bpy.data.objects[tag + side] for side in (" lower", " upper")]
        rings[tag] = [(part, ring_indices(part)) for part in parts]

    # Do not re-pair by nearest distance after deformation.
    results = {}
    try:
        for frame in range(1, 50):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            for tag, parts in rings.items():
                lower, upper = [positions(ob, ids, graph) for ob, ids in parts]
                gap = max((p - q).length for p, q in zip(lower, upper))
                results[frame, tag] = 1000 * gap * scene.unit_settings.scale_length
    finally:
        scene.frame_set(original)

    for f in (1, 25, 49):
        print(f"Frame {f:02d}    A {results[f, 'A']:.4f} mm    B {results[f, 'B']:.4f} mm")
    print(f"Max B over 49 frames: {max(results[f, 'B'] for f in range(1, 50)):.6f} mm")

    # At x = radius, 50% of the rotation chord is r*sin(angle/2).
    target_mm = 60 * sin(radians(55 / 2))
    if abs(results[25, "A"] - target_mm) > .01:
        raise RuntimeError("Expected the intentional A-side gap at the peak bend")
    if any(v > .001 for (f, tag), v in results.items() if tag == "B" or f in (1, 49)):
        raise RuntimeError("Unexpected separation in the reference scene")


if __name__ == "__main__":
    measure()
