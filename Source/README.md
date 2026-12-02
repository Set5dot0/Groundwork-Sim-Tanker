# Ready-Set-Gas Semi

Targets Groundwork Simulator 0.1.4.8 Windows x64. The dealer adds an
18-character Ready-Set-Gas Semi title and product group 3, subtype 1 at a
price of 35,000. Successful native purchases keep the trailer kind native
and persist a unique `ready-set-gas-` trailer ID. The normal Fuel Trailer
continues to use its original item, model, hitch and 4,000 L fuel limit.
The dealer's pending delivery now uses the same tanker ID it will see
in the world, allowing it to recognize when the tanker arrives.
The save merge restores that ID and the fifth-wheel approach clears the
front collision boxes while retaining the low rear frame.

The 13.70 m tanker uses its own model path, scale, collision, three-axle rig,
fifth-wheel setup and 25,000 L capacity. Version 0.3.19 uses the game's stock
in-cab refuel action to fill the occupied vehicle from the tanker. Patch data is reversible and requires
the exact known 0.1.4.8 baseline for each supported executable. The package
contains no game executable.

## Rebuild

Use the composition source from the matching Groundwork Mod Launcher with
Python 3, GCC and GNU binutils on x86-64 Linux or WSL. Provide the original
0.1.4.8 Windows executable and the matching Menu Map Selector executable.

```sh
python3 -B /path/to/launcher/Composition/build_profile_deltas.py \
  --stock-exe /path/to/stock/game.exe \
  --selector-exe /path/to/menu-selector/game.exe \
  --tanker-zip /path/to/Ready-Set-Gas_Semi_v0.3.19.zip \
  --profile tanker --output ./profiles
```

The generated `profiles/tanker.json` contains the shipped runtime variants with the dedicated dealer thumbnail.
The installation manifest also records supported older hashes for upgrades.

Tanker v0.3.4 ties the center rear marker housing to both frame uprights.
The ladder uses bolted foot plates, fitted standoffs and a supported
catwalk landing.

The tanker's left and right axle contacts and both towing support paths
use the same custom rig dimensions. Running and brake light rectangles
follow the revised lamp faces. In v0.3.6 the red center rear markers follow
the running lights at their regular running brightness.

The lens material change can be reproduced from the v0.3.5 GLB with Python 3.

```sh
python3 Render/split_center_markers.py /path/to/v0.3.5/Ready-Set-Gas_Semi.glb /path/to/output/Ready-Set-Gas_Semi.glb
```

With the original Blender source scene, export a v0.3.5-style GLB first.
Then run the material step on the exported GLB.

```sh
blender -b /path/to/Ready-Set-Gas_Semi.blend --python Render/rebuild_model.py -- /path/to/output
```

In v0.3.5, the inner rods and pads export as the native
`Platform_Trailer_Landing_Leg` node. The pads sit at the tyre contact
plane when deployed and rise 0.42 m when hitched. The outer sleeves and
braces are part of the chassis.

Tanker v0.3.8 limits the abrupt change in trailer angle to 0.75° per
1/120-second towing step. Both native towing update paths apply the same
limit. The hitch retains its normal kingpin pivot.

Tanker v0.3.11 relocates the complete landing gear assembly 0.80 m rearward. `Render/move_landing_gear.py` reproduces the model change from the v0.3.10 GLB.

Tanker v0.3.12 fits collision to the shell, frame and service hardware.
The fuel modules use the labeled valve positions for interaction and transfer,
including when the trailer rotates or tilts. Rebuild the bolted front socket
mount and plumbed side valves from the matching v0.3.11 GLB with Python 3 and NumPy.

```sh
python3 Render/fit_service_hardware.py /path/to/v0.3.11/Ready-Set-Gas_Semi.glb /path/to/output/Ready-Set-Gas_Semi.glb
```
