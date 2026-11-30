"""Byte-checked PE composition and reversible installer deltas."""
import hashlib
import struct

def strip_models(payload, parts, models):
    packed = bytearray()
    cursor = 0
    for part in sorted(parts,key=lambda part:part['offsetInPayload']):
        data = models[part['assetIndex']]
        position = part['offsetInPayload']
        assert cursor <= position <= len(payload)-len(data)
        assert payload[position:position+len(data)] == data
        packed.extend(payload[cursor:position])
        cursor = position+len(data)
    packed.extend(payload[cursor:])
    return bytes(packed)




ORIGINAL_SHA256 = "c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c"
SELECTOR_SHA256 = "ed4c446a5f5f693cf8eee1de0b8922fa73d0b1a2a235ea565a9927bbffc7f9d7"
RELEASE = "0.1.4.8"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def align(value, boundary):
    return (value + boundary - 1) & -boundary


class PE:
    def __init__(self, data):
        self.data = data
        self.header = struct.unpack_from("<I", data, 0x3C)[0]
        self.optional = self.header + 24
        self.table = self.optional + struct.unpack_from("<H", data, self.header + 20)[0]
        self.n_sections = struct.unpack_from("<H", data, self.header + 6)[0]
        self.base = struct.unpack_from("<Q", data, self.optional + 24)[0]
        self.section_align, self.raw_align = struct.unpack_from("<II", data, self.optional + 32)
        self.image_size, self.header_size = struct.unpack_from("<II", data, self.optional + 56)
        self.sections = {}
        for i in range(self.n_sections):
            header = self.table + 40*i
            name, virtual, rva, size, offset = struct.unpack_from("<8sIIII", data, header)
            self.sections[name.rstrip(b"\0").decode()] = (virtual, rva, size, offset)

    def offset(self, va):
        for virtual, rva, size, offset in self.sections.values():
            displacement = va - self.base - rva
            if 0 <= displacement < min(virtual, size):
                return offset + displacement
        raise ValueError(f"Address {va:#x} is outside the supported image")

    def section(self, name, size, va, raw_size, offset, characteristics):
        return struct.pack(
            "<8sIIIIIIHHI", name.encode().ljust(8, b"\0"), size, va - self.base, raw_size,
            offset, 0, 0, 0, 0, characteristics,
        )


def make_variant(kind, source, output, spans, insert_offset, model_offsets, models):
    changes = []
    end = 0
    for start, size in sorted(set(spans)):
        assert start >= end and start + size <= len(source), (hex(start), size, hex(end))
        old = source[start:start + size]
        new = output[start:start + size]
        if old != new:
            changes.append({"offset": start, "before": old.hex(), "after": new.hex()})
        end = start + size
    payload_end = insert_offset + len(output) - len(source)
    payload = output[insert_offset:payload_end]
    model_parts = [
        {"assetIndex": index, "offsetInPayload": offset - insert_offset}
        for index, offset in enumerate(model_offsets)
    ]
    patch_bytes = strip_models(payload, model_parts, models)
    # Verify substitution in both directions without copying entire executable
    # images. All edit sites precede the certificate insertion.
    original = memoryview(source)
    result = memoryview(output)
    cursor = 0
    for change in changes:
        start = change['offset']
        before = bytes.fromhex(change['before'])
        after = bytes.fromhex(change['after'])
        end = start + len(before)
        assert cursor <= start < end <= insert_offset and len(before) == len(after)
        assert result[cursor:start] == original[cursor:start]
        assert original[start:end] == before and result[start:end] == after
        cursor = end
    assert result[cursor:insert_offset] == original[cursor:insert_offset]
    assert result[payload_end:] == original[insert_offset:]
    return {
        "kind": kind, "inputSha256": sha256(source), "inputSize": len(source),
        "outputSha256": sha256(output), "outputSize": len(output), "changes": changes,
        "insertOffset": insert_offset, "append": patch_bytes.hex(),
        "modelParts": model_parts,
    }


def pe_checksum(data, offset):
    previous = struct.unpack_from("<I", data, offset)[0]
    words = memoryview(data).cast("H")
    total = sum(words) - (previous & 0xffff) - (previous >> 16)
    total = (total & 0xffff) + (total >> 16)
    total = (total & 0xffff) + (total >> 16)
    return (total & 0xffff) + len(data)


def assert_no_relocations(pe, spans):
    virtual, _, _, raw = pe.sections[".reloc"]
    end = raw + virtual
    while raw < end:
        page, size = struct.unpack_from("<II", pe.data, raw)
        assert size >= 8 and size % 2 == 0 and raw + size <= end
        for offset in range(raw+8, raw+size, 2):
            entry = struct.unpack_from("<H", pe.data, offset)[0]
            kind, delta = entry >> 12, entry & 4095
            if kind == 0:
                continue
            assert kind == 10
            pos = pe.offset(pe.base + page + delta)
            assert all(pos+8 <= start or pos >= start+width for start, width in spans)
        raw += size
    assert raw == end


