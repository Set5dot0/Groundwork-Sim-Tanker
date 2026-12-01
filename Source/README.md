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
fifth-wheel setup and 25,000 L capacity. Patch data is reversible and requires
the exact known 0.1.4.8 baseline for each supported executable. The package
contains no game executable.

## Rebuild

With Python 3, GCC and GNU binutils on x86-64 Linux, run this from Source.

```sh
python3 build_tanker.py --stock /path/to/stock/game.exe \
  --selector /path/to/menu-selector/game.exe --model ../Ready-Set-Gas_Semi.glb \
  --work /path/to/output
```

Use `--prior-patch` with the previous standalone 0.1.4.8 manifest to support
upgrading from it using its verified original backup. The output
`Ready_Set_Gas_Patch.json` goes next to the GLB and installer.

Tanker v0.3.4 ties the center rear marker housing to both frame uprights.
The ladder uses bolted foot plates, fitted standoffs and a supported
catwalk landing.

The tanker's left and right axle contacts and both towing support paths
use the same custom rig dimensions. Running and brake light rectangles
follow the revised lamp faces. Rebuild the asset with the original Blender source scene:

```sh
blender -b /path/to/Ready-Set-Gas_Semi.blend --python Render/rebuild_model.py -- /path/to/output
```

In v0.3.5, the inner rods and pads export as the native
`Platform_Trailer_Landing_Leg` node. The pads sit at the tyre contact
plane when deployed and rise 0.42 m when hitched. The outer sleeves and
braces are part of the chassis.
