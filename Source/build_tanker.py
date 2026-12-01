"""Compile the versioned Ready-Set-Gas standalone and launcher modules."""

import argparse
import hashlib
import json
from pathlib import Path

from build_combination import IMAGE_BASE
from build_profile_deltas import build_delta

SOURCE = Path(__file__).resolve().parent
MODEL_PATH = "models/ready-set-gas-semi.glb"


def native_address(number):
    return int(number, 0) if isinstance(number, str) else number


def prepare_modules(modules, model, work):
    """Normalize the tanker module descriptors for the shared linker."""
    model = model.resolve(strict=True)
    with model.open("rb") as stream:
        asset_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    bundle = {
        "sources": [],
        "symbols": {},
        "edits": [],
        "hooks": [],
        "references": [],
        "assets": [{
            "assetFile": model.name, "assetPath": MODEL_PATH,
            "assetSha256": asset_sha, "sourcePath": str(model),
        }],
    }
    for path in modules:
        path = path.resolve(strict=True)
        data = json.loads(path.read_text(encoding="utf-8"))
        for file in data.get("sources", []):
            bundle["sources"].append(str((path.parent / file).resolve(strict=True)))
        for name, value in data.get("symbols", {}).items():
            address = native_address(value)
            if name in bundle["symbols"] and bundle["symbols"][name] != address:
                raise ValueError(f"Conflicting native address for {name}")
            bundle["symbols"][name] = address
        for field in ("edits", "hooks", "references"):
            for change in data.get(field, []):
                item = dict(change)
                rva = item.pop("rva", None)
                item["address"] = (IMAGE_BASE + native_address(rva) if rva is not None else
                                   native_address(item["address"]))
                if field == "hooks" and "before" in item:
                    item["original"] = item.pop("before")
                if field == "references":
                    item["originalTarget"] = native_address(item["originalTarget"])
                bundle[field].append(item)
    dest = work / "ready-set-gas-module.json"
    dest.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", required=True, type=Path)
    parser.add_argument("--selector", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--dealer-card", type=Path,
                        default=SOURCE.parent / "Ready-Set-Gas_Semi_Store_Card.png")
    parser.add_argument("--module", action="append", type=Path,
                        help="Override the packaged native module list")
    parser.add_argument("--prior-patch", type=Path,
                        help="Previous same-game standalone manifest for in-place updates")
    parser.add_argument("--work", required=True, type=Path)
    options = parser.parse_args()
    work = options.work
    work.mkdir(parents=True, exist_ok=True)
    configured = options.module
    if configured is None:
        paths = json.loads((SOURCE / "modules.json").read_text(encoding="utf-8"))
        configured = [SOURCE / name for name in paths]
    module = prepare_modules(configured, options.model, work)
    image = options.dealer_card.resolve(strict=True)
    data = json.loads(module.read_text())
    data["assets"].append({
        "assetFile": image.name,
        "assetPath": "ui/store-cards/ready-set-gas-semi.png",
        "assetSha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "sourcePath": str(image),
    })
    module.write_text(json.dumps(data, indent=2) + "\n")
    inputs = [("original", options.stock)]
    if options.selector is not None:
        inputs.append(("menu-selector", options.selector))
    output = {}
    for kind, exe in inputs:
        patch = work / f"{kind}-patch.json"
        symbols = work / f"{kind}-symbols.json"
        build_delta(exe, [SOURCE / "reader.json", module, SOURCE / "StoreIcons/store_icons.json"], work, patch,
                    input_kind=kind, symbols_path=symbols)
        current = json.loads(patch.read_text(encoding="utf-8"))
        if not output:
            output = current
        else:
            assert current["assets"] == output["assets"]
            output["variants"].extend(current["variants"])
    if options.prior_patch is not None:
        prior = json.loads(options.prior_patch.read_text(encoding="utf-8"))
        accepted = {variant["inputSha256"] for variant in output["variants"]}
        output["legacyVariants"] = [
            {key: variant[key] for key in ("inputSha256", "outputSha256")}
            for variant in [*prior["variants"], *prior.get("legacyVariants", ())]
            if variant["inputSha256"] in accepted
        ]
    result = work / "Ready_Set_Gas_Patch.json"
    result.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
