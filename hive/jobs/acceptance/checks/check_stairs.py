"""Runs inside Blender with the worker's scene.blend open. Exit 1 with EXPECTED/SAW lines on failure."""
import sys
import bpy
from mathutils import Vector

def bounds(obj):
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return ([min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)])

problems = []
meshes = {obj.name: obj for obj in bpy.data.objects if obj.type == "MESH"}
def need(name):
    if name not in meshes:
        problems.append(f"EXPECTED a mesh object named '{name}', SAW mesh objects {sorted(meshes)}")
        return None
    return bounds(meshes[name])
if "Cube" in meshes:
    problems.append("EXPECTED the default Cube to be deleted, SAW it is still in the scene")

SUMMARY = "five steps with the required names, sizes and rise"
for index in range(1, 6):
    step = need(f"Step{index}")
    if step:
        size = [step[1][i] - step[0][i] for i in range(3)]
        if abs(size[0] - 1.0) > 0.02 or abs(size[1] - 0.3) > 0.02 or abs(size[2] - 0.18) > 0.01:
            problems.append(f"EXPECTED Step{index} to measure 1.0 x 0.3 x 0.18 m, SAW {[round(v, 3) for v in size]}")
        if abs(step[1][2] - 0.18 * index) > 0.01:
            problems.append(f"EXPECTED the upper face of Step{index} at height {round(0.18 * index, 2)} m, SAW {round(step[1][2], 3)}")
        if abs(step[0][1] - 0.3 * (index - 1)) > 0.01:
            problems.append(f"EXPECTED Step{index} to start at y = {round(0.3 * (index - 1), 2)} m, SAW y = {round(step[0][1], 3)}")

if problems:
    print("CHECK FAILED")
    print("\n".join(problems[:8]))
    sys.exit(1)
print("CHECK PASSED: " + SUMMARY)
