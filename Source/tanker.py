"""Adapt the verified Ready-Set-Gas Semi v0.2.1 package to the shared loader."""

import hashlib
import json
from pathlib import Path
import runpy
import struct
from zipfile import ZipFile

from build_combination import IMAGE_BASE

ARCHIVE_SHA256 = "a9e58baf5e6f5be58b8a83b4abac3dd6c1f981e0e02a23aa9672bdedba853247"
MODEL = "Ready-Set-Gas_Semi.glb"
MANIFEST = "Ready_Set_Gas_Patch.json"
SOURCE_MEMBERS = ("build_patch.py", "fuel_prompt.S", "eligibility.json", "rig.json")
CAPACITY_SYMBOL = "rsg_capacity"


def prepare_tanker(archive_path, work):
    with archive_path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Expected the verified Ready-Set-Gas Semi v0.2.1 archive.")
    path = work / "tanker"
    path.mkdir()
    with ZipFile(archive_path) as archive:
        for name in SOURCE_MEMBERS:
            (path / name).write_bytes(archive.read(f"Source/{name}"))
        (path / MODEL).write_bytes(archive.read(MODEL))
        release_manifest = json.loads(archive.read(MANIFEST))

    stock = runpy.run_path(str(path / "build_patch.py"))
    address = stock["native_address"]
    quote_address, quote_original = stock["PUMP_QUOTE_HOOK"], stock["PUMP_QUOTE_ORIGINAL"]
    modules = [json.loads((path / name).read_text()) for name in ("rig.json", "eligibility.json")]
    old_capacity, new_capacity = (struct.pack("<f", value).hex() for value in (4000.0, 25000.0))
    edits = [
        {"rva": rva, "before": old_capacity, "after": new_capacity}
        for rva in stock["CAPACITY_ENTRY_RVAS"]
    ]
    edits += [
        {"rva": stock[f"DEALER_{field}_RVA"], "before": stock[f"NATIVE_{field}"].hex(),
         "after": stock[f"TANKER_{field}"].hex()}
        for field in ("TITLE", "DESCRIPTION")
    ]
    hooks = [{"address": quote_address, "original": quote_original.hex(),
              "symbol": "rsg_pump_quote_tolerance"}]
    symbols = {
        "rsg_stock_quote_tolerance": stock["PUMP_QUOTE_TOLERANCE"],
        "rsg_quote_continue": quote_address + len(quote_original),
    }
    sources = ["fuel_prompt.S", "tanker_capacity.S"]
    for module in modules:
        edits.extend(module.get("edits", []))
        hooks.extend(
            {"address": IMAGE_BASE + address(hook["rva"]), "original": hook["before"],
             "symbol": hook["symbol"]} for hook in module.get("hooks", [])
        )
        sources.extend(module.get("sources", []))
        symbols.update({name: address(value) for name, value in module.get("symbols", {}).items()})

    (path / "tanker_capacity.S").write_text(
        '.section .rodata,"a",@progbits\n.p2align 2\n'
        f'.global {CAPACITY_SYMBOL}\n{CAPACITY_SYMBOL}: .float 25000.0\n'
        '.section .note.GNU-stack,"",@progbits\n'
    )
    asset, = release_manifest["assets"]
    if asset["assetFile"] != MODEL or asset["assetPath"] != stock["ASSET_PATH"]:
        raise ValueError("Ready-Set-Gas asset identity does not match its source package.")
    bundle = {
        "sources": sources,
        "hooks": hooks,
        "symbols": symbols,
        "assets": [dict(asset, sourcePath=MODEL)],
        "edits": [
            {"address": IMAGE_BASE + address(edit["rva"]), "before": edit["before"],
             "after": edit["after"]} for edit in edits
        ],
        "references": [
            {"address": IMAGE_BASE + rva, "originalTarget": IMAGE_BASE + stock["NATIVE_CAPACITY_RVA"],
             "symbol": CAPACITY_SYMBOL} for rva in stock["CAPACITY_USES"]
        ],
    }
    module_path = path / "tanker_module.json"
    module_path.write_text(json.dumps(bundle))
    return module_path
