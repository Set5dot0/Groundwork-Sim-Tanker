# Native fuel checks

Build on x86-64 Linux with GCC.

```sh
gcc -O2 -Wall -Wextra -Werror native_fuel_checks.c native_fuel_checks.S -lm -o native_fuel_checks
./native_fuel_checks /path/to/game-tanker.exe
./native_fuel_checks /path/to/original/game.exe --stock
```

Use the supported Groundwork Simulator 0.1.4.8 fixtures. These checks map
the PE image privately and perform native fuel operations against isolated
state. The input file is opened read-only. The test runner can exercise both
stock and Menu Map Selector variants.

- Check every patched reference and all four native trailer capacity records.
- Decode existing and full fuel amounts through the native MessagePack
  float reader used for the save's `fuel_litres` field.
- Restore saved fuel using the native post-load capacity checks.
- Request a normal pump quote from an empty tank through its final fraction
  of a litre.
- Verify pump targeting for empty, full and previously full 4,000 L states.
- Check the fuel gauge displays a previously full trailer as 16% in the mod.
- Fill to exactly 25,000 L and check that additional fuel cannot overfill it.
- Check conservation and capacity limits in native trailer-to-trailer and
  trailer-to-machine transfers.
- Confirm standard generators keep their 120 L capacity.

These checks run individual native operations. A Windows playthrough covers
the complete campaign loop and rendered scene.

## Tractor coupling and tanker geometry

```sh
gcc -O2 -Wall -Wextra -Werror native_hitch_checks.c native_hitch_drive.S -lm -o native_hitch_checks
gcc -O2 -Wall -Wextra -Werror probe_semi_geometry.c -lm -o probe_semi_geometry
./native_hitch_checks /path/to/game-tanker.exe
./probe_semi_geometry /path/to/game-tanker.exe
```
