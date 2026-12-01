"""Prepare the v0.2.7 Railway sources and verified assets for the joint fixture."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile


ARCHIVE_SHA256 = "ed285090a97416b5d1abdd396deb5b07211017a65c1d28bd1902bb4a9b72f5c8"
RAIL_SOURCE = "source/0.1.4.8/"
RUNTIME = (
    "train_live_hook.S", "train_samples.S", "train_motion.S", "train_drive.c",
    "train_loop.c", "train_loop_samples.S", "train_mountain_samples.S",
    "train_perimeter_samples.S", "main_map_identity.S", "train_caboose_material.S",
    "train_freight.c", "train_input.c", "train_input.S", "train_camera.c",
    "train_camera.S", "train_sound.c", "train_collision.c", "train_collision.S",
    "train_caboose.c", "train_ride.c", "train_asset.S",
)
ROLE_FILES = (
    "mountain_asset_roles.json", "perimeter_asset_roles.json",
    "freight_asset_roles.json",
)


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_member(archive, member, target):
    with archive.open(member) as source, target.open("wb") as output:
        shutil.copyfileobj(source, output)


def railway_model_roles(source):
    spec = importlib.util.spec_from_file_location("rail_model_roles", source / "link_freight.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.model_roles(*(source / path for path in ROLE_FILES))


def write_marker_source(path, markers):
    mask = sum(1 << ordinal for ordinal in markers)
    lines = [
        '.section .train_models,"a",@progbits',
        ".p2align 3",
        ".global train_marker_models, train_marker_mask",
        "train_marker_mask:",
        f" .quad {mask & ((1 << 64) - 1):#x}, {mask >> 64:#x}",
        "train_marker_models:",
        " .byte " + ", ".join(str(markers.get(ordinal, 255)) for ordinal in range(128)),
        '.section .note.GNU-stack,"",@progbits',
    ]
    path.write_text("\n".join(lines) + "\n")


def take_asset(archive, asset, extracted_assets, work):
    name = asset["assetFile"]
    supplied = extracted_assets / name if extracted_assets else None
    if supplied and supplied.is_file():
        path = supplied
    else:
        path = work / "assets" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file():
            write_member(archive, name, path)
    if sha256(path) != asset["assetSha256"]:
        raise ValueError(f"Railway asset {name} differs from the v0.2.7 release.")
    return dict(asset, sourcePath=str(path.resolve()))


def prepare(archive_path, work, extracted_assets):
    if sha256(archive_path) != ARCHIVE_SHA256:
        raise ValueError("Expected the verified Groundwork Railway Shuttle v0.2.7 archive.")
    source = work / "src"
    source.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path) as archive:
        required = set(RUNTIME) | {
            "link_freight.py", "railway_hooks.json", "test_train_drive.c",
        }
        required.update(
            Path(name).name for name in archive.namelist()
            if name.startswith(RAIL_SOURCE) and name.endswith(".h")
        )
        for name in required:
            write_member(archive, RAIL_SOURCE + name, source / name)
        for name in ROLE_FILES:
            write_member(archive, name, source / name)
        manifest = json.loads(archive.read("Rail_Patch_Data.json"))
        assets = [take_asset(archive, asset, extracted_assets, work) for asset in manifest["assets"]]

    roles, markers = railway_model_roles(source)
    if roles != [(asset["assetFile"], asset["assetPath"]) for asset in assets]:
        raise ValueError("Asset order does not match the Railway marker table.")
    write_marker_source(source / "rail_marker_tables.S", markers)
    config = json.loads((source / "railway_hooks.json").read_text())
    reader = [hook for hook in config["hooks"] if hook["symbol"] == "train_reader"]
    if len(reader) != 1:
        raise ValueError("Expected a single shared Railway asset-reader hook.")
    hook_source = Path(__file__).resolve().with_name("train_keys.patch")
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p0", "-i", str(hook_source)], cwd=source, check=True)

    bundle = {
        "gameVersion": manifest["gameVersion"],
        "baseSha256": config["original_sha256"],
        "menuSelectorSha256": next(
            item["inputSha256"] for item in manifest["variants"] if item["kind"] == "menu-selector"
        ),
        "sources": [f"src/{name}" for name in (*RUNTIME, "rail_marker_tables.S")],
        "hooks": [hook for hook in config["hooks"] if hook["symbol"] != "train_reader"],
        "symbols": {
            name: address for name, address in config["symbols"].items()
            if not name.startswith("train_reader_")
        },
        "assets": assets,
    }
    (work / "rail_modules.json").write_text(json.dumps(bundle, indent=2) + "\n")
    print(f"Verified {len(assets)} Railway assets and prepared {len(bundle['hooks'])} Railway hooks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--assets", type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.work, args.assets)
