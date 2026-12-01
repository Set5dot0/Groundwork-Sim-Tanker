"""Build and inspect one combined test executable from an exact .7 selector base."""

import argparse
import json
import mmap
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from pe_tools import PE, SELECTOR_SHA256, align, assert_no_relocations, pe_checksum, sha256

IMAGE_BASE = 0x140000000
SECTION_LAYOUT = [
    (".cptcode", 0x60000020),
    (".cptbody", 0x40000040),
    (".cptdata", 0xc0000040),
]

CFLAGS = [
    "-std=c11", "-O2", "-ffreestanding", "-fno-builtin", "-fno-plt", "-fPIC",
    "-fno-asynchronous-unwind-tables", "-fno-unwind-tables", "-fno-stack-protector",
    "-fno-reorder-blocks-and-partition", "-mno-red-zone", "-maccumulate-outgoing-args",
    "-ffp-contract=off",
]


def amalgamate_modules(paths):
    hooks, sources, symbols, assets = [], [], {}, []
    seen_sources = set()
    for path in paths:
        module = json.loads(path.read_text())
        hooks.extend(module.get("hooks", ()))
        for name, address in module.get("symbols", {}).items():
            if name in symbols and address != symbols[name]:
                raise ValueError(f"Conflicting native symbol {name}.")
            symbols[name] = address
        for name in module.get("sources", ()):
            source = (path.parent / name).resolve(strict=True)
            if source in seen_sources:
                raise ValueError(f"Duplicate compiled source {source}.")
            sources.append(source)
            seen_sources.add(source)
        for entry in module.get("assets", ()):
            asset = dict(entry)
            asset["sourcePath"] = str((path.parent / entry["sourcePath"]).resolve(strict=True))
            assets.append(asset)

    shared_paths = [asset["assetPath"] for asset in assets]
    if len(shared_paths) != len(set(shared_paths)):
        raise ValueError("Multiple assets use the same Groundwork path.")
    return hooks, sources, symbols, assets


def write_asset_assembly(path, assets):
    if not assets:
        raise ValueError("A combined build needs at least one asset.")

    lines = [
        '.section .combined_models,"a",@progbits',
        ".p2align 3",
        ".global quarry_asset_table, quarry_asset_table_end",
        "quarry_asset_table:",
    ]
    for ordinal, asset in enumerate(assets):
        name = asset["assetPath"]
        if not name.isascii() or not name or len(name) > 120:
            raise ValueError(f"Invalid virtual asset path {name!r}.")
        item = Path(asset["sourcePath"]).read_bytes()
        if sha256(item) != asset["assetSha256"]:
            raise ValueError(f"Asset digest changed for {name!r}.")
        if name.endswith(".glb"):
            assert item[:4] == b"glTF"
            assert struct.unpack_from("<II", item, 4) == (2, len(item))
        if name.endswith(".png"):
            assert item[:8] == b"\x89PNG\r\n\x1a\n"
        record = f".Lrecord{ordinal}"
        lines.extend([
            f"{record}:",
            f".quad .Lpath{ordinal}-{record}, {len(name)}",
            f".quad combined_asset_{ordinal}-{record}, .Lend{ordinal}-combined_asset_{ordinal}",
        ])
    lines.append("quarry_asset_table_end:")
    for ordinal, asset in enumerate(assets):
        lines += [f".Lpath{ordinal}:", ".ascii " + json.dumps(asset["assetPath"])]
    for ordinal, asset in enumerate(assets):
        lines += [
            ".p2align 4",
            f".global combined_asset_{ordinal}",
            f"combined_asset_{ordinal}:",
            ".incbin " + json.dumps(asset["sourcePath"]),
            f".Lend{ordinal}:",
        ]
    lines.append('.section .note.GNU-stack,"",@progbits')
    path.write_text("\n".join(lines) + "\n")


def compile_payload(code_va, sources, symbols, assets, work):
    asset_source = work / "assets.S"
    write_asset_assembly(asset_source, assets)
    linker_script = work / "payload.ld"
    assignments = "\n".join(f"{symbol} = {address:#x};" for symbol, address in symbols.items())
    linker_script.write_text(assignments + f"""
SECTIONS {{
 . = {code_va:#x};
 .cptcode : {{ *(.train_code) *(.text*) *(.rodata*) }}
 . = ALIGN(0x1000);
 .cptbody : {{ *(.combined_models) *(.train_models) *(.quarry_model) }}
 . = ALIGN(0x1000);
 .cptdata : {{ *(.train_data) *(.data*) *(.bss*) *(COMMON) }}
 /DISCARD/ : {{ *(.note*) *(.comment*) *(.eh_frame*) *(.gnu*) }}
}}
""")
    compiled = []
    for index, source in enumerate([*sources, asset_source]):
        obj = work / f"module{index}.o"
        subprocess.run([
            "gcc", *(CFLAGS if source.suffix == ".c" else ()), "-I", str(source.parent),
            "-Wa,-I," + str(source.parent), "-c", str(source), "-o", str(obj),
        ], check=True)
        compiled.append(obj)

    elf = work / "combined.elf"
    subprocess.run([
        "ld", "--no-undefined", "--entry=train_reader", "-T", str(linker_script), "-o",
        str(elf), *(str(obj) for obj in compiled),
    ], check=True)
    for obj in compiled:
        obj.unlink()
    names = {}
    for line in subprocess.check_output(["nm", "--defined-only", str(elf)], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            names[fields[2]] = int(fields[0], 16)
    sections = {}
    for name, _ in SECTION_LAYOUT:
        out = work / (name + ".bin")
        subprocess.run(["objcopy", "-O", "binary", "--only-section=" + name, str(elf), str(out)],
                       check=True)
        payload = out.read_bytes()
        out.unlink()
        assert payload
        sections[name] = payload
    section_listing = subprocess.check_output(["objdump", "-h", str(elf)], text=True)
    allocated = set()
    for match in re.finditer(r"^\s*\d+\s+(\S+).*\n\s+(.*)$", section_listing, re.MULTILINE):
        name, flags = match.groups()
        if "ALLOC" in flags:
            allocated.add(name)
    if allocated != set(sections):
        raise ValueError(f"Unmapped needed linker sections {sorted(allocated ^ set(sections))}.")
    return names, sections


def verify_asset_table(data, symbols, assets):
    pe = PE(data)
    start = symbols["quarry_asset_table"]
    end = symbols["quarry_asset_table_end"]
    assert end - start == 32 * len(assets)
    for index, asset in enumerate(assets):
        addr = start + index * 32
        name_offset, name_length, data_offset, data_length = struct.unpack_from(
            "<qQqQ", data, pe.offset(addr)
        )
        name = pe.offset(addr + name_offset)
        model = pe.offset(addr + data_offset)
        assert data[name:name + name_length].decode("ascii") == asset["assetPath"]
        assert addr + data_offset == symbols[f"combined_asset_{index}"]
        assert sha256(memoryview(data)[model:model + data_length]) == asset["assetSha256"]


def build(base_path, modules, work, staging):
    work.mkdir(parents=True, exist_ok=True)
    hooks, sources, externs, assets = amalgamate_modules(modules)
    with base_path.open("rb") as base_stream, mmap.mmap(
        base_stream.fileno(), 0, access=mmap.ACCESS_READ
    ) as base:
        if sha256(base) != SELECTOR_SHA256:
            raise ValueError("Expected the exact Windows 0.1.4.8 Menu Map Selector input.")
        pe = PE(base)
        assert (pe.n_sections, pe.base, pe.section_align, pe.raw_align) == (8, IMAGE_BASE, 4096, 512)
        code_va = pe.base + pe.image_size
        with TemporaryDirectory(prefix="groundwork-combined-", dir=staging) as directory:
            symbols, sections = compile_payload(code_va, sources, externs, assets, Path(directory))
        edits = {}

        def edit(offset, payload):
            if offset < 0 or offset + len(payload) > len(base):
                raise ValueError(f"Edit is out of bounds at {offset:#x}.")
            if any(offset < p + len(data) and p < offset + len(payload) for p, data in edits.items()):
                raise ValueError(f"Overlapping native edits at {offset:#x}.")
            edits[offset] = payload

        for hook in hooks:
            va = hook["address"]
            offset = pe.offset(va)
            original = bytes.fromhex(hook["original"])
            if len(original) < 5 or base[offset:offset + len(original)] != original:
                raise ValueError(f"Original instructions differ at {hook['symbol']} ({va:#x}).")
            transfer = hook.get("transfer", "jump")
            if transfer == "call":
                assert original[0] == 0xe8 and len(original) == 5
                opcode = b"\xe8"
            elif transfer in {"jump", "jmp"}:
                opcode = b"\xe9"
            else:
                raise ValueError(f"Unknown hook transfer {transfer}.")
            branch = opcode + struct.pack("<i", symbols[hook["symbol"]] - va - 5)
            edit(offset, branch.ljust(len(original), b"\x90"))

        certificate = pe.optional + 112 + 4 * 8
        start, certificate_size = struct.unpack_from("<II", base, certificate)
        assert len(base) == start + certificate_size
        assert start == max(raw + size for _, _, size, raw in pe.sections.values())
        sections_table = bytearray()
        payload = bytearray()
        va = code_va
        raw_sizes = []
        for section, attributes in SECTION_LAYOUT:
            data = sections[section]
            raw_size = align(len(data), pe.raw_align)
            sections_table.extend(pe.section(section, len(data), va, raw_size,
                                             start + len(payload), attributes))
            payload.extend(data.ljust(raw_size, b"\0"))
            raw_sizes.append(raw_size)
            va = align(va + len(data), pe.section_align)
        table_end = pe.table + pe.n_sections * 40
        assert table_end + len(sections_table) <= pe.header_size
        assert not any(base[table_end:table_end + len(sections_table)])
        edit(table_end, sections_table)
        edit(pe.header + 6, struct.pack("<H", pe.n_sections + len(SECTION_LAYOUT)))
        for relative, increment in [(4, raw_sizes[0]), (8, sum(raw_sizes[1:]))]:
            original_size, = struct.unpack_from("<I", base, pe.optional + relative)
            edit(pe.optional + relative, struct.pack("<I", original_size + increment))
        edit(pe.optional + 56, struct.pack("<I", va - pe.base))
        edit(certificate, struct.pack("<I", start + len(payload)))
        assert_no_relocations(pe, [(offset, len(data)) for offset, data in edits.items()])

        pending = work / "game-combined.building"
        final = work / "game-combined.exe"
        checksum = pe.optional + 64
        try:
            with pending.open("w+b") as output:
                shutil.copyfileobj(base_stream, output)
                output.seek(start)
                output.write(payload)
                output.write(base[start:])
                for offset, data in edits.items():
                    output.seek(offset)
                    output.write(data)
                output.flush()
                with mmap.mmap(output.fileno(), 0) as result:
                    struct.pack_into("<I", result, checksum, pe_checksum(result, checksum))
                    verify_asset_table(result, symbols, assets)
                    cursor = 0
                    edited_spans = [(start, start + len(data)) for start, data in edits.items()]
                    edited_spans.append((checksum, checksum + 4))
                    with memoryview(base) as original, memoryview(result) as rebuilt:
                        for beginning, end in sorted(edited_spans):
                            assert rebuilt[cursor:beginning] == original[cursor:beginning]
                            cursor = end
                        assert rebuilt[cursor:start] == original[cursor:start]
                        assert rebuilt[start + len(payload):] == original[start:]
                    new_sha = sha256(result)
            pending.replace(final)
        finally:
            pending.unlink(missing_ok=True)
    (work / "symbols.json").write_text(json.dumps(symbols, indent=2) + "\n")
    (work / "assets.json").write_text(json.dumps([
        {**a, "assetFile": a["sourcePath"]} for a in assets
    ], indent=2) + "\n")
    test_record = {
        "gameVersion": "0.1.4.8",
        "baseSha256": SELECTOR_SHA256,
        "testSha256": new_sha,
        "nativeHookCount": len(hooks),
        "assetCount": len(assets),
        "hooks": hooks,
    }
    (work / "build_verification.json").write_text(json.dumps(test_record, indent=2) + "\n")
    print(f"{len(hooks)} checked hooks, {len(assets)} verified assets.")
    print(f"Combined fixture {final} SHA-256 {new_sha}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--staging", type=Path)
    parser.add_argument("--module", type=Path, required=True, action="append")
    args = parser.parse_args()
    build(args.base.resolve(), [p.resolve() for p in args.module], args.work.resolve(), args.staging)
