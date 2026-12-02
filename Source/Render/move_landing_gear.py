"""Move the fixed and telescoping Ready-Set-Gas landing gear aft together."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import numpy as np


SOURCE_SHA256 = "a7ffb09f311d717b580fd396fb25c6ab5cf145de708e3b17844ac585cea39f64"
AFT_METERS = 0.80
# Bounds of the individual model-space meshes in the supplied GLB. Fold the
# signed X ranges for the mirrored parts and keep the leads on the chassis.
FIXED_GEAR = (
    ("04 • Blue-black powder coat", (.5525, .6700, 2.2200), (.7075, 1.3700, 2.3800), 112),
    ("04 • Blue-black powder coat", (.5730, .8465, 1.6332), (.6870, 1.4335, 2.2968), 64),
    ("10 • Dark running gear", (.0000, .8612, 2.2590), (.6432, 1.3688, 2.3410), 64),
    ("03 • Brushed stainless", (.5900, 1.1040, 2.2840), (1.0334, 1.3233, 2.4827), 60),
    ("14 • Body gasket and hose", (.8537, 1.2231, 2.3847), (1.0363, 1.3369, 2.5153), 32),
)


def read_glb(blob):
    magic, version, total, json_size, tag = struct.unpack_from("<4sIII4s", blob)
    if (magic, version, total, tag) != (b"glTF", 2, len(blob), b"JSON"):
        raise ValueError("Expected the original Ready-Set-Gas GLB")
    json_end = 20 + json_size
    binary_size, tag = struct.unpack_from("<I4s", blob, json_end)
    if tag != b"BIN\0" or json_end + 8 + binary_size != len(blob):
        raise ValueError("Expected one embedded GLB buffer")
    return json.loads(blob[20:json_end]), bytearray(blob[json_end + 8:])


def accessor_view(document, binary, index, shape, dtypes):
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    if accessor["type"] != shape or view["buffer"] != 0 or "sparse" in accessor:
        raise ValueError("Unexpected accessor in the Ready-Set-Gas model")
    dtype = np.dtype(dtypes[accessor["componentType"]])
    width = 3 if shape == "VEC3" else 1
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", width * dtype.itemsize)
    values = np.ndarray((accessor["count"], width), dtype, binary, offset, (stride, dtype.itemsize))
    return accessor, values


def gear_mask(material, points, triangles):
    expected = [(minimum, maximum, count) for name, minimum, maximum, count in FIXED_GEAR if name == material]
    mask = np.zeros(len(points), dtype=bool)
    if not expected:
        return mask

    # Weld UV and normal splits temporarily so each selection includes the
    # entire authored part, even where a diagonal brace lies inside a sleeve.
    coordinates, weld = np.unique(np.round(points.astype(np.float64), 5), axis=0, return_inverse=True)
    parents = list(range(len(coordinates)))

    def root(index):
        while index != parents[index]:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for first, second, third in weld[triangles]:
        group = root(first)
        parents[root(second)] = group
        parents[root(third)] = group

    components = {}
    for index in range(len(coordinates)):
        components.setdefault(root(index), []).append(index)
    movement = np.zeros(len(coordinates), dtype=bool)
    found = [0] * len(expected)
    for indices in components.values():
        points = coordinates[indices]
        minimum, maximum = points.min(axis=0), points.max(axis=0)
        left, right = minimum[0], maximum[0]
        minimum[0] = 0.0 if left < 0 < right else min(abs(left), abs(right))
        maximum[0] = max(abs(left), abs(right))
        for slot, (low, high, _) in enumerate(expected):
            if np.allclose(minimum, low, atol=.0002, rtol=0) and np.allclose(maximum, high, atol=.0002, rtol=0):
                found[slot] += len(indices)
                movement[indices] = True
                break

    if found != [count for _, _, count in expected]:
        raise ValueError(f"Unexpected landing gear geometry in {material}: {found} vertices")
    return movement[weld]


def move_landing_gear(source, destination):
    original = source.read_bytes()
    if hashlib.sha256(original).hexdigest() != SOURCE_SHA256:
        raise ValueError("Use the Ready-Set-Gas Semi v0.3.10 GLB as the source")
    document, binary = read_glb(original)
    translated_vertices = Counter()
    for node in document["nodes"]:
        moving = node["name"] == "Platform_Trailer_Landing_Leg"
        if node["name"] != "Fuel_Trailer_Body" and not moving:
            continue
        if any(key in node for key in ("translation", "rotation", "scale", "matrix")):
            raise ValueError("Landing gear triangles should be authored in trailer space")
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            accessor, points = accessor_view(document, binary, primitive["attributes"]["POSITION"], "VEC3", {5126: "<f4"})
            material = document["materials"][primitive["material"]]["name"]
            _, indices = accessor_view(document, binary, primitive["indices"], "SCALAR", {5123: "<u2", 5125: "<u4"})
            triangles = indices.reshape(-1, 3)
            mask = np.ones(len(points), dtype=bool) if moving else gear_mask(material, points, triangles)
            if not np.any(mask):
                continue
            selected = mask[triangles]
            if np.any(np.any(selected, axis=1) != np.all(selected, axis=1)):
                raise ValueError("A triangle crosses the landing gear geometry boundary")
            points[mask, 2] -= AFT_METERS
            accessor["min"] = points.min(axis=0).tolist()
            accessor["max"] = points.max(axis=0).tolist()
            translated_vertices[node["name"]] += np.count_nonzero(mask)
    if set(translated_vertices) != {"Fuel_Trailer_Body", "Platform_Trailer_Landing_Leg"}:
        raise ValueError("Expected fixed and retractable landing gear")

    payload = json.dumps(document, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    payload += b" " * (-len(payload) % 4)
    total = 28 + len(payload) + len(binary)
    destination.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, total, len(payload), b"JSON") + payload
        + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    move_landing_gear(arguments.source, arguments.destination)
