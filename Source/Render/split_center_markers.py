"""Give the Ready-Set-Gas center lenses a non-emissive material."""

import argparse
from itertools import chain
import json
from pathlib import Path
import struct


REFLECTOR = "11 • Red reflector"
CENTER_MARKER = "17 • Center rear marker lens"
CENTER_X = (-0.14, 0.0, 0.14)


def split_center_markers(source, destination):
    blob = source.read_bytes()
    magic, version, length, json_size, json_tag = struct.unpack_from("<4sIII4s", blob)
    if (magic, version, length, json_tag) != (b"glTF", 2, len(blob), b"JSON"):
        raise ValueError("Expected the Ready-Set-Gas GLB")
    json_end = 20 + json_size
    document = json.loads(blob[20:json_end])
    binary_size, binary_tag = struct.unpack_from("<I4s", blob, json_end)
    if binary_tag != b"BIN\0" or json_end + 8 + binary_size != len(blob):
        raise ValueError("Expected one embedded GLB buffer")
    binary = bytearray(blob[json_end + 8:])
    materials = document["materials"]
    if any(material["name"] == CENTER_MARKER for material in materials):
        destination.write_bytes(blob)
        return

    nodes = document["nodes"]
    body, = (node for node in nodes if node["name"] == "Fuel_Trailer_Body")
    primitives = document["meshes"][body["mesh"]]["primitives"]
    original, = (primitive for primitive in primitives if materials[primitive["material"]]["name"] == REFLECTOR)
    accessors = document["accessors"]
    views = document["bufferViews"]

    def accessor_bytes(index, component, kind, width):
        accessor = accessors[index]
        view = views[accessor["bufferView"]]
        if (accessor["componentType"], accessor["type"], view["buffer"]) != (component, kind, 0):
            raise ValueError("Unexpected reflector accessor format")
        if "byteStride" in view or "sparse" in accessor:
            raise ValueError("Expected tightly packed reflector data")
        offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        return memoryview(binary)[offset:offset + accessor["count"] * width]

    points = list(struct.iter_unpack("<3f", accessor_bytes(original["attributes"]["POSITION"], 5126, "VEC3", 12)))
    triangles = list(struct.iter_unpack("<3H", accessor_bytes(original["indices"], 5123, "SCALAR", 2)))

    def marker(x, y, z):
        if 1.016 < y < 1.064 and -8.484 < z < -8.462:
            for index, center in enumerate(CENTER_X):
                if abs(x - center) < 0.040:
                    return index
        return None

    per_marker = [[], [], []]
    reflectors = []
    for triangle in triangles:
        indices = {marker(*points[index]) for index in triangle}
        if len(indices) != 1:
            raise ValueError("A triangle overlaps the center lens split")
        position, = indices
        if position is None:
            reflectors.append(triangle)
        else:
            per_marker[position].append(triangle)
    if not reflectors or not all(per_marker):
        raise ValueError("Expected three rear center lenses")

    def add_indices(tris):
        payload = b"".join(struct.pack("<3H", *triangle) for triangle in tris)
        end = max(view.get("byteOffset", 0) + view["byteLength"] for view in views)
        offset = (end + 3) & ~3
        if offset + len(payload) > len(binary):
            binary.extend(bytes(offset + len(payload) - len(binary)))
        binary[offset:offset + len(payload)] = payload
        accessors.append({
            "bufferView": len(views), "componentType": 5123, "count": 3 * len(tris), "type": "SCALAR",
        })
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(payload), "target": 34963})
        return len(accessors) - 1

    # Reuse the original lighting normals, indices and normalized vertex colors.
    old_accessor = accessors[original["indices"]]
    old_view = views[old_accessor["bufferView"]]
    if old_accessor.get("byteOffset", 0) != 0:
        raise ValueError("Expected a dedicated reflector index buffer")
    unchanged = b"".join(struct.pack("<3H", *triangle) for triangle in reflectors)
    offset = old_view.get("byteOffset", 0)
    binary[offset:offset + len(unchanged)] = unchanged
    old_view["byteLength"] = len(unchanged)
    old_accessor["count"] = 3 * len(reflectors)
    lamp_material = {key: value for key, value in materials[original["material"]].items() if key != "emissiveFactor"}
    lamp_material["name"] = CENTER_MARKER
    lamp = dict(original, indices=add_indices(list(chain.from_iterable(per_marker))), material=len(materials))
    materials.append(lamp_material)
    primitives.insert(primitives.index(original) + 1, lamp)

    end = max(view.get("byteOffset", 0) + view["byteLength"] for view in views)
    binary_length = len(binary)
    while True:
        document["buffers"][0]["byteLength"] = binary_length
        text = json.dumps(document, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        text += b" " * (-len(text) % 4)
        needed = max((end + 3) & ~3, len(blob) - 28 - len(text))
        if binary_length == needed:
            break
        binary_length = needed
    binary = binary[:binary_length]
    binary.extend(bytes(binary_length - len(binary)))
    expected = 28 + len(text) + binary_length
    destination.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, expected, len(text), b"JSON") + text
        + struct.pack("<I4s", binary_length, b"BIN\0") + binary
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    split_center_markers(arguments.source, arguments.destination)
