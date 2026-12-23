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

SUMMARY = "table top and four legs have the required names, sizes and positions"
top = need("Top")
if top:
    size = [top[1][i] - top[0][i] for i in range(3)]
    if abs(size[0] - 1.2) > 0.02 or abs(size[1] - 0.8) > 0.02 or abs(size[2] - 0.05) > 0.01:
        problems.append(f"EXPECTED Top to measure 1.2 x 0.8 x 0.05 m, SAW {[round(v, 3) for v in size]}")
    if abs(top[1][2] - 0.75) > 0.01:
        problems.append(f"EXPECTED the upper face of Top at height 0.75 m, SAW {round(top[1][2], 3)}")
for index in range(1, 5):
    leg = need(f"Leg{index}")
    if leg and top:
        if abs(leg[0][2]) > 0.01:
            problems.append(f"EXPECTED Leg{index} to stand on the floor (lowest point z = 0), SAW z = {round(leg[0][2], 3)}")
        if abs(leg[1][2] - top[0][2]) > 0.01:
            problems.append(f"EXPECTED Leg{index} to reach the underside of Top (z = {round(top[0][2], 3)}), SAW its highest point at z = {round(leg[1][2], 3)}")
        if leg[0][0] < top[0][0] - 0.001 or leg[1][0] > top[1][0] + 0.001 or leg[0][1] < top[0][1] - 0.001 or leg[1][1] > top[1][1] + 0.001:
            problems.append(f"EXPECTED Leg{index} to sit inside the outline of Top, SAW it sticking out")

if problems:
    print("CHECK FAILED")
    print("\n".join(problems[:8]))
    sys.exit(1)
print("CHECK PASSED: " + SUMMARY)
