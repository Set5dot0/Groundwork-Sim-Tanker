# Ready-Set-Gas semi tanker source

The original Fuel Trailer receives a full-length mesh, six native wheel
positions, a kingpin, and larger body collision shapes. The executable patch
uses the tractor towing route for the fuel trailer. Fuel storage, the native
refueling system, and the trailer's save record still use its original kind.
The manifest defines reversible, byte-checked changes. The ZIP includes
neither the base game executable nor the game's asset archive.

Rebuild the patch on x86-64 Linux with Python 3, GCC, and GNU binutils.

```sh
python3 build_patch.py --original /path/to/stock/game.exe \
  --menu-selector /path/to/selector/game.exe \
  --model ../Ready-Set-Gas_Semi.glb --work /path/to/build-output
```

Stock-only builds can omit the Menu Map Selector argument. Use the generated
manifest beside the GLB and the installation scripts. Keep working game
executable copies private.
