"""Build reversible Ready-Set-Gas semi-tanker patches from verified local Groundwork 0.1.4.8 executables."""

import argparse
import json
import mmap
from pathlib import Path
import shutil
import struct
import subprocess

from pe_tools import ORIGINAL_SHA256, SELECTOR_SHA256, PE, align, assert_no_relocations, make_variant, pe_checksum, sha256

SOURCE = Path(__file__).resolve().parent
ASSET_PATH = "models/fuel-trailer.glb"
READER_HOOK = 5461992064
READER_PROLOGUE = bytes.fromhex("5657534883ec20")
READER_SYMBOLS = {
    "train_reader_return": READER_HOOK + len(READER_PROLOGUE),
    "train_reader_alloc": 5518517936,
    "train_reader_native_read": 5372428080,
    "train_reader_native_vectored": 5421173792,
    "train_reader_native_read_to_end": 5372370960,
    "train_reader_native_last": 5464012608,
    "train_reader_native_oom": 5523881877,
}
PUMP_QUOTE_HOOK = 0x144d454da
PUMP_QUOTE_ORIGINAL = bytes.fromhex("f30f10055ef20d05")
PUMP_QUOTE_TOLERANCE = 0x149e24740
NATIVE_CAPACITY_RVA = 0x9e21750
CAPACITY_ENTRY_RVAS = (
    0x9f78aa8,  # App trailer configuration
    0xa1b7fac,  # Yard pump's per-trailer-type prompt and session limits
    0xb1f36d4,  # Simulation trailer configuration
    0xb352cf8,  # Save restore cap for the native trailer type
)
# RVAs of the signed disp32 operands. Each belongs to a native FuelTrailer path.
CAPACITY_USES = {
    0x4b431f5: "vehicle HUD capacity",
    0x4d45cad: "pump interaction availability",
    0x4d45dad: "pump interaction availability",
    0x4d46648: "pump transfer target",
    0x7508093: "simulation fuel destination clamp",
    0x75080d6: "simulation fuel destination clamp",
    0x7508c77: "simulation trailer fill calculation",
    0x750a42c: "simulation trailer fuel limit",
    0x76dd88d: "equipment fuel capacity",
    0x76dd8de: "equipment fuel capacity",
}
DEALER_TITLE_RVA = 0xa0d43c7
NATIVE_TITLE = b"MOBILE FUEL BOWSER"
TANKER_TITLE = b"Ready-Set-Gas Semi"
DEALER_DESCRIPTION_RVA = 0xa0d43d9
NATIVE_DESCRIPTION = b"Carry four thousand litres from the yard pump and refuel machines in the field."
TANKER_DESCRIPTION = b"Haul 25,000 litres with a semi and refuel your machines from this fuel trailer."
SECTIONS = (
    (".rsgcode", 0x60000020),
    (".rsgmesh", 0x40000040),
    (".rsgdata", 0xC0000040),
)


def native_address(value):
    return int(value, 0) if isinstance(value, str) else value


def link_payload(asset, code_va, work, modules):
    # One exact virtual asset path is shadowed. All other reads fall through.
    model_source = work / "tanker_asset.S"
    model_source.write_text(f"""\
.section .rsg_model,"a",@progbits
.p2align 3
.global rsg_asset_table, rsg_asset_table_end
.global rsg_model_start, rsg_model_end
rsg_asset_table:
  .quad .Lpath-rsg_asset_table, {len(ASSET_PATH)}
  .quad rsg_model_start-rsg_asset_table, rsg_model_end-rsg_model_start
rsg_asset_table_end:
.Lpath: .ascii {json.dumps(ASSET_PATH)}
.p2align 4
rsg_model_start:
  .incbin {json.dumps(str(asset))}
rsg_model_end:
.section .rodata,"a",@progbits
.p2align 2
.global rsg_capacity
rsg_capacity: .float 25000.0
.section .note.GNU-stack,"",@progbits
""", encoding="utf-8")
    linker_script = work / "tanker.ld"
    external_symbols = {
        **READER_SYMBOLS,
        "rsg_stock_quote_tolerance": PUMP_QUOTE_TOLERANCE,
        "rsg_quote_continue": PUMP_QUOTE_HOOK + len(PUMP_QUOTE_ORIGINAL),
    }
    module_sources = []
    for module in modules:
        for name, address in module.get("symbols", {}).items():
            if name in external_symbols:
                raise ValueError(f"Duplicate native linker symbol {name}")
            external_symbols[name] = native_address(address)
        module_sources.extend(SOURCE / name for name in module.get("sources", []))
    externals = "\n".join(f"{name} = {va:#x};" for name, va in external_symbols.items())
    linker_script.write_text(externals + f"""
SECTIONS {{
 . = {code_va:#x};
 .rsgcode : {{ *(.train_code) *(.text) *(.rodata) }}
 . = ALIGN(0x1000);
 .rsgmesh : {{ *(.rsg_model) }}
 . = ALIGN(0x1000);
 .rsgdata : {{ *(.train_data) }}
 /DISCARD/ : {{ *(.note*) *(.comment*) }}
}}
""", encoding="utf-8")
    objects = []
    for source in (SOURCE / "asset_reader.S", SOURCE / "fuel_prompt.S", *module_sources, model_source):
        obj = work / (source.stem + ".o")
        subprocess.run(["gcc", "-c", source, "-o", obj], check=True)
        objects.append(obj)
    elf = work / "tanker.elf"
    subprocess.run(["ld", "--no-undefined", "--entry=train_reader", "-T", linker_script,
                    "-o", elf, *objects], check=True)
    names = {}
    for line in subprocess.check_output(["nm", "--defined-only", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            names[fields[2]] = int(fields[0], 16)
    sections = {}
    for name, _ in SECTIONS:
        raw = work / (name + ".bin")
        subprocess.run(["objcopy", "-O", "binary", "--only-section=" + name, elf, raw], check=True)
        sections[name] = raw.read_bytes()
        if not sections[name]:
            raise ValueError(f"Missing linked section {name}")
    code_end = code_va + len(sections[".rsgcode"])
    code_symbols = ["train_reader", "rsg_pump_quote_tolerance", "rsg_capacity"]
    code_symbols.extend(hook["symbol"] for module in modules for hook in module.get("hooks", []))
    for symbol in code_symbols:
        if not code_va <= names[symbol] < code_end:
            raise ValueError(f"{symbol} is outside the packaged code section")
    return names, sections


def build(kind, source_path, model_path, work, modules):
    work.mkdir(parents=True, exist_ok=True)
    expected_hash, expected_sections = {
        "original": (ORIGINAL_SHA256, 6),
        "menu-selector": (SELECTOR_SHA256, 8),
    }[kind]
    with source_path.open("rb") as origin, mmap.mmap(origin.fileno(), 0, access=mmap.ACCESS_READ) as source:
        if sha256(source) != expected_hash:
            raise ValueError(f"{source_path} does not match verified Groundwork 0.1.4.8 {kind}")
        pe = PE(source)
        if (pe.n_sections, pe.base, pe.raw_align, pe.section_align) != (expected_sections, 0x140000000, 0x200, 0x1000):
            raise ValueError("Unexpected PE header")
        va = pe.base + pe.image_size
        names, sections = link_payload(model_path, va, work, modules)
        edits = {}

        def replace_at(offset, before, after):
            if len(before) != len(after) or source[offset:offset + len(before)] != before:
                raise ValueError(f"Unexpected bytes at file offset {offset:#x}")
            if any(offset < pos + len(value) and offset + len(after) > pos for pos, value in edits.items()):
                raise ValueError(f"Overlapping edits at file offset {offset:#x}")
            edits[offset] = after

        def write_u32(offset, value):
            replace_at(offset, source[offset:offset + 4], struct.pack("<I", value))

        def detour(site, before, symbol):
            jump = b"\xe9" + struct.pack("<i", names[symbol] - (site + 5))
            replace_at(pe.offset(site), before, jump.ljust(len(before), b"\x90"))

        detour(READER_HOOK, READER_PROLOGUE, "train_reader")
        detour(PUMP_QUOTE_HOOK, PUMP_QUOTE_ORIGINAL, "rsg_pump_quote_tolerance")
        capacity_offset = pe.offset(pe.base + NATIVE_CAPACITY_RVA)
        if source[capacity_offset:capacity_offset + 4] != struct.pack("<f", 4000.0):
            raise ValueError("Native fuel capacity constant differs")
        for entry_rva in CAPACITY_ENTRY_RVAS:
            replace_at(pe.offset(pe.base + entry_rva),
                       struct.pack("<f", 4000.0), struct.pack("<f", 25000.0))
        for operand_rva in CAPACITY_USES:
            operand_va = pe.base + operand_rva
            before = struct.pack("<i", pe.base + NATIVE_CAPACITY_RVA - (operand_va + 4))
            after = struct.pack("<i", names["rsg_capacity"] - (operand_va + 4))
            replace_at(pe.offset(operand_va), before, after)
        replace_at(pe.offset(pe.base + DEALER_TITLE_RVA), NATIVE_TITLE, TANKER_TITLE)
        replace_at(pe.offset(pe.base + DEALER_DESCRIPTION_RVA), NATIVE_DESCRIPTION, TANKER_DESCRIPTION)
        for module in modules:
            for edit in module.get("edits", []):
                address = pe.base + native_address(edit["rva"])
                replace_at(pe.offset(address), bytes.fromhex(edit["before"]), bytes.fromhex(edit["after"]))
            for hook in module.get("hooks", []):
                address = pe.base + native_address(hook["rva"])
                detour(address, bytes.fromhex(hook["before"]), hook["symbol"])

        certificate_entry = pe.optional + 112 + 4 * 8
        insert, certificate_size = struct.unpack_from("<II", source, certificate_entry)
        if insert != max(offset + size for _, _, size, offset in pe.sections.values()) or insert + certificate_size != len(source):
            raise ValueError("Unexpected certificate location")
        headers = bytearray()
        payload = bytearray()
        model_offsets = []
        model = model_path.read_bytes()
        added_code = 0
        added_data = 0
        for name, flags in SECTIONS:
            raw = sections[name]
            raw_size = align(len(raw), pe.raw_align)
            file_offset = insert + len(payload)
            headers.extend(pe.section(name, len(raw), va, raw_size, file_offset, flags))
            if name == ".rsgmesh":
                begin = names["rsg_model_start"] - va
                end = names["rsg_model_end"] - va
                if raw[begin:end] != model:
                    raise ValueError("Linked game model differs")
                model_offsets.append(file_offset + begin)
            if name == ".rsgcode":
                added_code += raw_size
            else:
                added_data += raw_size
            payload.extend(raw.ljust(raw_size, b"\0"))
            va = align(va + len(raw), pe.section_align)

        new_headers = pe.table + 40 * pe.n_sections
        if new_headers + len(headers) > pe.header_size:
            raise ValueError("No space in PE header")
        replace_at(new_headers, bytes(len(headers)), headers)
        replace_at(pe.header + 6, struct.pack("<H", pe.n_sections),
                   struct.pack("<H", pe.n_sections + len(SECTIONS)))
        write_u32(pe.optional + 4, struct.unpack_from("<I", source, pe.optional + 4)[0] + added_code)
        write_u32(pe.optional + 8, struct.unpack_from("<I", source, pe.optional + 8)[0] + added_data)
        write_u32(pe.optional + 56, va - pe.base)
        write_u32(certificate_entry, insert + len(payload))
        spans = [(offset, len(value)) for offset, value in edits.items()]
        assert_no_relocations(pe, spans)

        pending = work / "game-tanker.building"
        output = work / "game-tanker.exe"
        origin.seek(0)
        with pending.open("w+b") as fixture:
            shutil.copyfileobj(origin, fixture)
            fixture.seek(insert)
            fixture.write(payload)
            fixture.write(source[insert:])
            for offset, after in edits.items():
                fixture.seek(offset)
                fixture.write(after)
            fixture.flush()
            with mmap.mmap(fixture.fileno(), 0) as result:
                checksum = pe.optional + 64
                struct.pack_into("<I", result, checksum, pe_checksum(result, checksum))
                variant = make_variant(kind, source, result, [*spans, (checksum, 4)],
                                       insert, model_offsets, [model])
        pending.replace(output)
        (work / "symbols.json").write_text(json.dumps(names, indent=2) + "\n", encoding="utf-8")
        print(f'{kind}: {len(CAPACITY_USES)} scoped fuel references and {len(CAPACITY_ENTRY_RVAS)} table entries, stock asset fallback, and reversible patch verified.')
        return variant


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--menu-selector", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    model_path = args.model.resolve(strict=True)
    model = model_path.read_bytes()
    if len(model) < 20 or struct.unpack_from("<4sII", model) != (b"glTF", 2, len(model)):
        raise ValueError("Expected a binary glTF 2.0 model")
    inputs = [("original", args.original)]
    if args.menu_selector is not None:
        inputs.append(("menu-selector", args.menu_selector))
    modules = [json.loads((SOURCE / name).read_text(encoding="utf-8"))
               for name in ("rig.json", "eligibility.json")]
    variants = [build(kind, path, model_path, args.work / kind, modules) for kind, path in inputs]
    input_hashes = {variant["inputSha256"] for variant in variants}
    candidates = json.loads((SOURCE / "legacy_variants.json").read_text(encoding="utf-8"))
    manifest = {
        "gameVersion": "0.1.4.8",
        "assets": [{"assetFile": model_path.name, "assetPath": ASSET_PATH, "assetSha256": sha256(model)}],
        "variants": variants,
        "legacyVariants": [variant for variant in candidates if variant["inputSha256"] in input_hashes],
    }
    target = args.work / "Ready_Set_Gas_Patch.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
