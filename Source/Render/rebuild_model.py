"""Rebuild the 45 ft tanker's physically mounted lights and rails."""
import json
from pathlib import Path
import struct
import sys

import bpy
from mathutils import Matrix, Vector

OUTPUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
ROOT = bpy.data.objects["ReadySetGas"]
GAME = ROOT.users_collection[0]
WHEEL_PREFIX = "Platform_Trailer_Wheels_"
LANDING_LEG = "Platform_Trailer_Landing_Leg"
STOP = "Fuel_Trailer_Body_lambert1"
MARKER = "Fuel_Trailer_Body_lambert2"
LAMP_NAMES = (STOP, MARKER)
bpy.context.view_layer.update()


def reparent(obj):
    transform = obj.matrix_world.copy()
    for collection in list(obj.users_collection):
        collection.objects.unlink(obj)
    GAME.objects.link(obj)
    obj.parent = ROOT
    obj.matrix_world = transform


def block(name, center, size, material, bevel=0):
    x, y, z = center
    dx, dy, dz = size
    bpy.ops.mesh.primitive_cube_add(size=1, location=Vector((x, -z, y)))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = (dx, dz, dy)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("Formed edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    reparent(obj)
    return obj


def join(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    return objects[0]


def fit_geometry():
    dark = bpy.data.materials["10 • Dark running gear"]
    polished = bpy.data.materials["02 • Satin alloy"]
    red = bpy.data.objects[STOP].data.materials[0]
    bpy.data.objects.remove(bpy.data.objects[STOP], do_unlink=True)
    for i in (0, 3):
        name = f"Circular tail lamp bezel.{i:03d}" if i else "Circular tail lamp bezel"
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)

    for i in (1, 2, 4, 5):
        sign = -1 if i < 3 else 1
        for form in ("bezel", "lens"):
            bpy.data.objects[f"Circular tail lamp {form}.{i:03d}"].location.x -= sign * 0.025

    stop_lenses = []
    for side in (-1, 1):
        block("Stop lamp housing", (side * 1.13, 1.156, -8.478),
              (0.207, 0.136, 0.066), dark, 0.012)
        block("Stop lamp polished surround", (side * 1.13, 1.156, -8.507),
              (0.194, 0.116, 0.015), polished, 0.005)
        lens = block("Stop lamp lens", (side * 1.13, 1.156, -8.518),
                     (0.169, 0.089, 0.015), red, 0.003)
        stop_lenses.append(lens)
        block("Lamp pod chassis mount", (side * 0.78, 1.205, -8.375),
              (0.55, 0.17, 0.21), dark, 0.017)
        for z in (-7.758, -6.268, -3.879, -2.037, 0.292, 2.590, 3.920, 4.605):
            block("Rub rail mounting bracket", (side * 1.08, 1.454, z),
                  (0.248, 0.206, 0.105), dark, 0.010)
        for z in (-4.005, -1.930, 1.880):
            block("Side guard frame mount", (side * 0.853, 1.31, z),
                  (0.697, 0.126, 0.116), dark, 0.009)
        for z in (-0.650, 0.788):
            block("Fuel cabinet hanger", (side * 0.747, 1.423, z),
                  (0.46, 0.14, 0.16), dark, 0.010)
        for z in (-8.333, -5.020):
            block("Fender transverse brace", (side * 0.779, 1.250, z),
                  (0.59, 0.105, 0.108), dark, 0.009)
    # The lens mesh remains a single named native surface.
    for lens in stop_lenses:
        bpy.context.view_layer.objects.active = lens
        for mod in list(lens.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    group = join(stop_lenses)
    group.name = group.data.name = STOP
    ROOT["TankerRigRevision"] = "0.3.3"


def game_point(xyz):
    x, y, z = xyz
    return Vector((x, -z, y))


def tube(name, start, stop, radius, material, sides=16):
    offset = stop - start
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=radius, depth=offset.length,
                                        location=(start + stop) * 0.5)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = offset.to_track_quat("Z", "Y").to_euler()
    bpy.context.view_layer.update()
    obj.data.materials.append(material)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    reparent(obj)
    return obj


def fit_rear_mounts():
    dark = bpy.data.materials["10 • Dark running gear"]
    steel = bpy.data.materials["03 • Brushed stainless"]
    satin = bpy.data.materials["02 • Satin alloy"]
    shell = bpy.data.objects["Elliptical steel shell"]
    inverse = shell.matrix_world.inverted()
    directions = inverse.to_3x3()
    normal_matrix = directions.transposed()

    def on_shell(origin, direction):
        hit, point, normal, _ = shell.ray_cast(inverse @ origin, directions @ direction)
        if not hit:
            raise ValueError(f"Missing ladder attachment surface near {tuple(origin)}")
        return shell.matrix_world @ point, (normal_matrix @ normal).normalized()

    # The bar touches both fixed underride-guard risers. The existing three
    # lenses sit just behind its rear face in their original center housing.
    block("Rear marker support crossbar", (0, 1.04, -8.416),
          (1.52, 0.108, 0.088), dark, 0.008)
    for x in (-0.689, 0.689):
        block("Marker crossbar end plate", (x, 1.042, -8.467),
              (0.099, 0.094, 0.024), dark, 0.004)
        for y in (1.017, 1.066):
            tube("Marker crossbar fastener", game_point((x, y, -8.477)),
                 game_point((x, y, -8.487)), 0.012, satin, 6)

    # The old straight spacers ended short of the outer part of the domed tank.
    for obj in list(ROOT.children):
        if obj.name.startswith("Rear ladder mounting spacer"):
            bpy.data.objects.remove(obj, do_unlink=True)
    for x in (0.70, 1.00):
        block("Rear ladder foot plate", (x, 1.284, -8.423),
              (0.126, 0.042, 0.15), steel, 0.006)
        tube("Rear ladder foot socket", game_point((x, 1.284, -8.438)),
             game_point((x, 1.345, -8.438)), 0.044, steel)
        for z in (-8.375, -8.477):
            tube("Rear ladder foot fastener", game_point((x, 1.302, z)),
                 game_point((x, 1.318, z)), 0.012, satin, 6)
        for y in (2.28, 3.052):
            seat, normal = on_shell(game_point((x, y, -8.48)), Vector((0, -1, 0)))
            tube("Rear ladder saddle pad", seat - 0.012 * normal,
                 seat + 0.019 * normal, 0.061, steel)
            tube("Rear ladder standoff", seat, game_point((x, y, -8.436)), 0.028, dark)

    # Extend the catwalk under both upper ends, with legs seated on the shell.
    block("Rear ladder catwalk landing", (0.47, 3.630, -6.23),
          (0.586, 0.035, 0.398), dark, 0.007)
    for x in (0.37, 0.67):
        block("Upper ladder rail socket", (x, 3.642, -6.22),
              (0.088, 0.069, 0.124), steel, 0.008)
    for z in (-6.345, -6.115):
        x = 0.64
        seat, normal = on_shell(game_point((x, 3.69, z)), Vector((0, 0, -1)))
        tube("Catwalk support foot", seat - 0.010 * normal,
             seat + 0.017 * normal, 0.063, steel)
        tube("Catwalk landing support", seat, game_point((x, 3.630, z)), 0.037, dark)


def landing_parts():
    return [obj for obj in ROOT.children if obj.name.startswith(("Parking leg foot", "Parking leg inner tube"))]


def fit_landing_legs():
    parts = landing_parts()
    if len(parts) != 4:
        raise ValueError("Expected two landing pads and two inner shafts")
    for obj in parts:
        transform = obj.matrix_world.copy()
        inverse = transform.inverted()
        points = [transform @ vertex.co for vertex in obj.data.vertices]
        bottom = min(point.z for point in points)
        top = max(point.z for point in points)
        # Blender's Z is the game's Y. Leave each shaft inside its fixed
        # sleeve with the feet down and with the native 0.42 m lift applied.
        new_bottom, new_top = (0.0, top - bottom) if "foot" in obj.name else (0.076, top)
        for vertex, point in zip(obj.data.vertices, points):
            point.z = new_bottom + (point.z - bottom) * (new_top - new_bottom) / (top - bottom)
            vertex.co = inverse @ point
        obj.data.update()


revision = ROOT.get("TankerRigRevision")
if revision not in ("0.3.3", "0.3.4", "0.3.5"):
    fit_geometry()
if revision not in ("0.3.4", "0.3.5"):
    fit_rear_mounts()
if revision != "0.3.5":
    fit_landing_legs()
    ROOT["TankerRigRevision"] = "0.3.5"
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT / "Ready-Set-Gas_Semi.blend"))

# Keep all six native wheel origins and one mesh/material per moving wheel.
# Fixed chassis geometry and lamp surfaces share the trailer scene transform.
bpy.ops.object.select_all(action="DESELECT")
for obj in list(GAME.objects):
    if obj.type == "MESH":
        bpy.context.view_layer.objects.active = obj
        for modifier in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=modifier.name)

moving_legs = join(landing_parts())
moving_legs.data.transform(ROOT.matrix_world.inverted() @ moving_legs.matrix_world)
moving_legs.matrix_parent_inverse = Matrix.Identity(4)
moving_legs.matrix_basis = Matrix.Identity(4)
moving_legs.name = moving_legs.data.name = LANDING_LEG

wheels = [obj for obj in ROOT.children if obj.name.startswith(WHEEL_PREFIX)]
for pivot in [ROOT, *wheels]:
    meshes = [obj for obj in pivot.children if obj.type == "MESH" and obj.name not in (*LAMP_NAMES, LANDING_LEG)]
    model = join(meshes)
    if pivot == ROOT:
        model.name = "Fuel_Trailer_Body"
    else:
        name = pivot.name
        center = pivot.location.copy()
        bpy.context.view_layer.update()
        model.data.transform(Matrix.Translation(-center) @ model.matrix_world)
        model.parent = ROOT
        model.matrix_parent_inverse = Matrix.Identity(4)
        model.location = center
        model.rotation_euler = (0, 0, 0)
        model.scale = (1, 1, 1)
        bpy.data.objects.remove(pivot, do_unlink=True)
        model.name = name
    model.data.name = model.name

for obj in GAME.objects:
    if obj.type != "MESH":
        continue
    color_layer = obj.data.color_attributes.new(name="Color", type="FLOAT_COLOR", domain="CORNER")
    obj.data.color_attributes.active_color = color_layer
    materials = [mat.diffuse_color[:] for mat in obj.data.materials]
    for polygon in obj.data.polygons:
        color = materials[polygon.material_index]
        for loop in polygon.loop_indices:
            color_layer.data[loop].color = color
    if obj.name.startswith(WHEEL_PREFIX):
        obj.data.materials.clear()
        mat = bpy.data.materials.new(obj.name)
        mat.use_nodes = True
        mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.75
        obj.data.materials.append(mat)
        for polygon in obj.data.polygons:
            polygon.material_index = 0

bpy.ops.object.select_all(action="DESELECT")
for obj in GAME.objects:
    obj.select_set(True)
output_glb = OUTPUT / "Ready-Set-Gas_Semi.glb"
bpy.ops.export_scene.gltf(filepath=str(output_glb), export_format="GLB", use_selection=True,
                         export_extras=True, export_yup=True, export_cameras=False,
                         export_lights=False, export_animations=False, export_vertex_color="ACTIVE")

# Native game shaders import normalized linear RGBA16 vertex colors.
blob = output_glb.read_bytes()
json_length, json_tag = struct.unpack_from("<II", blob, 12)
end = 20 + json_length
data = json.loads(blob[20:end])
binary_size, binary_tag = struct.unpack_from("<II", blob, end)
binary = bytearray(blob[end + 8:end + 8 + binary_size])
color_accessors = {prim["attributes"]["COLOR_0"] for mesh in data["meshes"] for prim in mesh["primitives"]}
for index in sorted(color_accessors):
    accessor = data["accessors"][index]
    if accessor["componentType"] == 5123 and accessor.get("normalized"):
        continue
    if accessor["componentType"] != 5126 or accessor["type"] != "VEC4":
        raise ValueError("Unexpected Blender color format")
    view = data["bufferViews"][accessor["bufferView"]]
    stride = view.get("byteStride", 16)
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    vertex_colors = bytearray()
    for i in range(accessor["count"]):
        rgba = struct.unpack_from("<4f", binary, start + stride * i)
        vertex_colors.extend(struct.pack("<4H", *(round(max(0.0, min(1.0, value)) * 65535) for value in rgba)))
    binary.extend(b"\0" * (-len(binary) % 4))
    accessor["bufferView"] = len(data["bufferViews"])
    accessor.pop("byteOffset", None)
    accessor["componentType"] = 5123
    accessor["normalized"] = True
    data["bufferViews"].append({"buffer": 0, "byteOffset": len(binary),
                                "byteLength": len(vertex_colors), "target": 34962})
    binary.extend(vertex_colors)

for material in data["materials"]:
    material.setdefault("pbrMetallicRoughness", {})["baseColorFactor"] = [1, 1, 1, 1]
used_views = {accessor["bufferView"] for accessor in data["accessors"]}
used_views.update(image["bufferView"] for image in data.get("images", []) if "bufferView" in image)
compacted = bytearray()
views = []
view_indices = {}
for index in sorted(used_views):
    view = data["bufferViews"][index]
    start = view.get("byteOffset", 0)
    compacted.extend(b"\0" * (-len(compacted) % 4))
    view_indices[index] = len(views)
    views.append(dict(view, byteOffset=len(compacted)))
    compacted.extend(binary[start:start + view["byteLength"]])
for entry in (*data["accessors"], *data.get("images", [])):
    if "bufferView" in entry:
        entry["bufferView"] = view_indices[entry["bufferView"]]
data["bufferViews"] = views
binary = compacted
binary.extend(b"\0" * (-len(binary) % 4))
data["buffers"][0]["byteLength"] = len(binary)
document = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode()
document += b" " * (-len(document) % 4)
output_glb.write_bytes(
    struct.pack("<4sIIII", b"glTF", 2, len(document) + len(binary) + 28, len(document), json_tag)
    + document + struct.pack("<II", len(binary), binary_tag) + binary
)
