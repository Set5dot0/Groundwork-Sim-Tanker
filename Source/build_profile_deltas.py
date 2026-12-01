"""Build published patch deltas without writing a new game executable."""

import argparse
import hashlib
import json
import mmap
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from build_combination import (
    IMAGE_BASE, SECTION_LAYOUT, amalgamate_modules, compile_payload,
)
from pe_tools import ORIGINAL_SHA256, PE, SELECTOR_SHA256, align, assert_no_relocations, sha256
from rail.prepare_rail import prepare
from tanker import prepare_tanker

SOURCE = Path(__file__).resolve().parent
PROFILE_NAMES = (
    "rail-slots", "rail-coupe", "slots-coupe", "rail-slots-coupe",
    "rail-tanker", "slots-tanker", "coupe-tanker", "rail-slots-tanker",
    "rail-coupe-tanker", "slots-coupe-tanker", "rail-slots-coupe-tanker",
)


def stream_image(base, edits, start, payload):
    cursor = 0
    for offset, replacement in sorted(edits.items()):
        yield base[cursor:offset]
        yield replacement
        cursor = offset + len(replacement)
    yield base[cursor:start]
    yield payload
    yield base[start:]


def image_checksum(chunks):
    total = size = 0
    carry = b""
    for chunk in chunks:
        size += len(chunk)
        if carry and chunk:
            total += int.from_bytes(carry + bytes(chunk[:1]), "little")
            chunk = chunk[1:]
            carry = b""
        words_end = len(chunk) & ~1
        total += sum(memoryview(chunk)[:words_end].cast("H"))
        if words_end < len(chunk):
            carry = bytes(chunk[words_end:])
    total += int.from_bytes(carry, "little")
    total = (total & 0xffff) + (total >> 16)
    total = (total & 0xffff) + (total >> 16)
    return (total & 0xffff) + size


def generate_payload(pe, start, sections):
    payload = bytearray()
    section_table = bytearray()
    sizes = []
    address = pe.base + pe.image_size
    body_address = None
    body_offset = None
    for name, attributes in SECTION_LAYOUT:
        contents = sections.pop(name)
        size = align(len(contents), pe.raw_align)
        if name == ".cptbody":
            body_address, body_offset = address, len(payload)
        section_table.extend(pe.section(
            name, len(contents), address, size, start + len(payload), attributes,
        ))
        payload.extend(contents)
        payload.extend(bytes(size - len(contents)))
        sizes.append(size)
        address = align(address + len(contents), pe.section_align)
    return payload, section_table, sizes, address, body_address, body_offset


def remove_bundled_assets(payload, body_address, body_offset, symbols, assets):
    stored = bytearray()
    models = []
    cursor = 0
    table = symbols["quarry_asset_table"]
    assert symbols["quarry_asset_table_end"] - table == len(assets)*32
    for index, asset in enumerate(assets):
        address = table + index*32
        record = body_offset + address - body_address
        name_rel, name_len, data_rel, data_len = struct.unpack_from("<qQqQ", payload, record)
        name = record + name_rel
        assert payload[name:name + name_len].decode("ascii") == asset["assetPath"]
        offset = record + data_rel
        assert offset == body_offset + symbols[f"combined_asset_{index}"] - body_address
        assert cursor <= offset <= len(payload) - data_len
        assert sha256(memoryview(payload)[offset:offset+data_len]) == asset["assetSha256"]
        stored.extend(payload[cursor:offset])
        cursor = offset + data_len
        models.append({"assetIndex": index, "offsetInPayload": offset})
    stored.extend(payload[cursor:])
    return stored.hex(), models


def build_delta(base_path, module_paths, staging, output, input_kind="menu-selector", symbols_path=None):
    base_hash, base_sections = {
        "original": (ORIGINAL_SHA256, 6),
        "menu-selector": (SELECTOR_SHA256, 8),
    }[input_kind]
    hooks, sources, symbols, assets = amalgamate_modules(module_paths)
    with base_path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        if sha256(mapped) != base_hash:
            raise ValueError(f"Expected the exact Windows 0.1.4.8 {input_kind} executable.")
        base = memoryview(mapped)
        pe = PE(base)
        assert (pe.n_sections, pe.base, pe.section_align, pe.raw_align) == (base_sections, IMAGE_BASE, 4096, 512)
        with TemporaryDirectory(prefix="groundwork-profile-", dir=staging) as directory:
            names, sections = compile_payload(pe.base + pe.image_size, sources, symbols, assets, Path(directory))

        cert_directory = pe.optional + 112 + 4*8
        insert_at, cert_length = struct.unpack_from("<II", base, cert_directory)
        assert insert_at + cert_length == len(base)
        assert insert_at == max(raw + size for _, _, size, raw in pe.sections.values())
        payload, table, sizes, address, body_address, body_offset = generate_payload(pe, insert_at, sections)
        edits = {}

        def edit(offset, data):
            assert 0 <= offset <= insert_at - len(data)
            assert all(offset + len(data) <= at or offset >= at + len(value) for at, value in edits.items())
            edits[offset] = data

        for hook in hooks:
            address_at = hook["address"]
            at = pe.offset(address_at)
            before = bytes.fromhex(hook["original"])
            assert len(before) >= 5 and base[at:at + len(before)] == before, hook["symbol"]
            method = hook.get("transfer", "jump")
            if method == "call":
                assert before[0] == 0xe8 and len(before) == 5
                opcode = b"\xe8"
            elif method in ("jump", "jmp"):
                opcode = b"\xe9"
            else:
                raise ValueError(f"Unknown hook transfer {method}.")
            branch = opcode + struct.pack("<i", names[hook["symbol"]] - address_at - 5)
            edit(at, branch.ljust(len(before), b"\x90"))

        for module_path in module_paths:
            module = json.loads(module_path.read_text())
            for change in module.get("edits", ()):
                at = pe.offset(change["address"])
                before, after = (bytes.fromhex(change[field]) for field in ("before", "after"))
                if len(before) != len(after) or base[at:at + len(before)] != before:
                    raise ValueError(f"Unexpected original bytes at {change['address']:#x}.")
                edit(at, after)
            for reference in module.get("references", ()):
                address_at = reference["address"]
                at = pe.offset(address_at)
                before = struct.pack("<i", reference["originalTarget"] - address_at - 4)
                if base[at:at + len(before)] != before:
                    raise ValueError(f"Unexpected original RIP-relative reference at {address_at:#x}.")
                edit(at, struct.pack("<i", names[reference["symbol"]] - address_at - 4))

        table_end = pe.table + pe.n_sections * 40
        assert table_end + len(table) <= pe.header_size
        assert not any(base[table_end:table_end + len(table)])
        edit(table_end, table)
        edit(pe.header + 6, struct.pack("<H", pe.n_sections + len(SECTION_LAYOUT)))
        for relative, increment in ((4, sizes[0]), (8, sum(sizes[1:]))):
            field = pe.optional + relative
            old, = struct.unpack_from("<I", base, field)
            edit(field, struct.pack("<I", old + increment))
        edit(pe.optional + 56, struct.pack("<I", address - pe.base))
        edit(cert_directory, struct.pack("<I", insert_at + len(payload)))
        checksum = pe.optional + 64
        edit(checksum, b"\0"*4)
        assert_no_relocations(pe, [(offset, len(data)) for offset, data in edits.items()])
        edits[checksum] = struct.pack("<I", image_checksum(stream_image(base, edits, insert_at, payload)))

        target_hash = hashlib.sha256()
        for chunk in stream_image(base, edits, insert_at, payload):
            target_hash.update(chunk)
        del chunk, pe
        append, parts = remove_bundled_assets(payload, body_address, body_offset, names, assets)
        changes = [
            {"offset": offset, "before": base[offset:offset + len(value)].hex(), "after": value.hex()}
            for offset, value in sorted(edits.items())
            if base[offset:offset + len(value)] != value
        ]
        target_size = len(base) + len(payload)
        base_size = len(base)
        base.release()

    manifest = {
        "gameVersion": "0.1.4.8",
        "assets": [{key: asset[key] for key in ("assetFile", "assetPath", "assetSha256")} for asset in assets],
        "variants": [{
            "kind": input_kind, "inputSha256": base_hash, "inputSize": base_size,
            "outputSha256": target_hash.hexdigest(), "outputSize": target_size, "insertOffset": insert_at,
            "changes": changes, "append": append, "modelParts": parts,
        }],
    }
    output.write_text(json.dumps(manifest, separators=(",", ":")) + "\n")
    if symbols_path:
        symbols_path.write_text(json.dumps(names, indent=2) + "\n")
    print(f"{output.name}  {len(hooks)} hooks, {len(assets)} assets, {output.stat().st_size} bytes")
    print(f"Reconstructed game.exe  {target_size} bytes, SHA-256 {target_hash.hexdigest()}", flush=True)


def module_order(path):
    return [path / name for name in json.loads((path / "module_order.json").read_text())]


def product_assets(slots, coupe):
    combined = []
    if coupe:
        combined += [
            (coupe/"Orange_Road_Coupe_PU44.glb", "models/map/quarry/orange-road-coupe-pu44.glb", "8ca289c2ed59234170e9b17b31fee8007fdeb781561d7897b7a13c1f7de2356f"),
            (coupe/"Orange_Road_Coupe_Store_Card.png", "ui/store-cards/orange-road-coupe.png", "cd51f8d29774fead37d1eda2f6ea1a5e2e1d021562c1e0095abe02baaad3c4db"),
        ]
    if slots:
        combined += [
            (slots/"Paydirt_Cabinet_Groundwork.glb", "models/map/quarry/paydirt-cabinet.glb", "c82a78b892ffb89847da106465a307cc8cf6b024b0858344c0addd84731d3ce0"),
            (slots/"Paydirt_Dealer_Card.png", "ui/store-cards/paydirt-cabinet.png", "bfceebf9ff2123ad03b8208f2a576f51cef4f05a9b6850aabece1aba4acd821d"),
        ]
    return {
        "assets": [
            {"assetFile": path.name, "assetPath": key, "assetSha256": expected, "sourcePath": str(path)}
            for path, key, expected in combined
        ]
    }


def profile_modules(name, slots, coupe, rail, tanker, temporary):
    selection = name.split("-")
    use_rail, use_slots, use_coupe, use_tanker = (
        entry in selection for entry in ("rail", "slots", "coupe", "tanker")
    )
    for selected, input_path in (
        (use_rail, rail), (use_slots, slots), (use_coupe, coupe), (use_tanker, tanker),
    ):
        if selected and input_path is None:
            raise ValueError(f"Inputs are missing for profile {name}.")
    modules = [rail] if use_rail else []
    if use_tanker and not (use_slots or use_coupe):
        modules.insert(0, SOURCE/"reader.json")
    if use_slots and use_coupe:
        modules.insert(0, SOURCE/"reader.json")
        economy = SOURCE/"economy" if use_rail else slots/"Source/Economy"
        modules += [
            SOURCE/"dealer/dealer.json", SOURCE/"vehicles/vehicles.json",
            slots/"Source/Bridge/bridge.json", economy/"paydirt_economy.json",
        ]
    elif use_slots:
        cabinet = slots/"Source/Cabinet"
        modules += [
            *module_order(cabinet), cabinet/"seat.json", slots/"Source/Bridge/bridge.json",
            slots/"Source/Economy/paydirt_economy.json",
        ]
    elif use_coupe:
        modules += module_order(coupe/"Source")
    assets = temporary/"products.json"
    assets.write_text(json.dumps(product_assets(slots if use_slots else None, coupe if use_coupe else None)))
    return [*modules, assets, tanker] if use_tanker else [*modules, assets]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selector-exe", type=Path)
    parser.add_argument("--stock-exe", type=Path, help="Build non-Railway variants without the selector.")
    parser.add_argument("--symbols", type=Path, help="Directory for linked symbol reports.")
    parser.add_argument("--railway-zip", type=Path)
    parser.add_argument("--railway-assets", type=Path)
    parser.add_argument("--railway-manifest", type=Path, help="Reuse a previously prepared Railway module manifest.")
    parser.add_argument("--slots", type=Path)
    parser.add_argument("--coupe", type=Path)
    parser.add_argument("--tanker-zip", type=Path, help="Ready-Set-Gas Semi v0.2.1 archive.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--staging", type=Path)
    parser.add_argument("--profile", action="append", choices=PROFILE_NAMES, required=True)
    args = parser.parse_args()
    if not args.selector_exe and (not args.stock_exe or any("rail" in name.split("-") for name in args.profile)):
        parser.error("--selector-exe is required for Railway profiles")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.symbols:
        args.symbols.mkdir(parents=True, exist_ok=True)
    def report(name):
        return args.symbols/f"{name}.json" if args.symbols else None
    slots = args.slots.resolve() if args.slots else None
    coupe = args.coupe.resolve() if args.coupe else None
    with TemporaryDirectory(prefix="groundwork-deltas-", dir=args.staging) as path:
        work = Path(path)
        rail = args.railway_manifest.resolve() if args.railway_manifest else None
        if args.railway_zip and rail is None:
            prepare(args.railway_zip.resolve(), work/"rail", args.railway_assets)
            rail = work/"rail/rail_modules.json"
        tanker = prepare_tanker(args.tanker_zip.resolve(), work) if args.tanker_zip else None
        for profile in args.profile:
            modules = profile_modules(profile, slots, coupe, rail, tanker, work)
            selected_output = output/f"{profile}.json"
            if args.selector_exe:
                build_delta(
                    args.selector_exe, modules, args.staging, selected_output,
                    symbols_path=report(profile),
                )
            if args.stock_exe and "rail" not in profile.split("-"):
                stock_name = profile + "-stock"
                stock_output = work/f"{stock_name}.json" if args.selector_exe else selected_output
                build_delta(
                    args.stock_exe, modules, args.staging, stock_output,
                    input_kind="original", symbols_path=report(stock_name),
                )
                if args.selector_exe:
                    selected = json.loads(selected_output.read_text())
                    stock = json.loads(stock_output.read_text())
                    assert selected["assets"] == stock["assets"]
                    selected["variants"] = stock["variants"] + selected["variants"]
                    selected_output.write_text(json.dumps(selected, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
