> *Dedicated to my good friend and mentor, Julien.*

# Super Mario Land 2: 6 Golden Coins

Select your original English V1.0 cartridge in the shared launcher and choose Play. The app prepares DX artwork and color data automatically; the original cartridge stays unchanged.

Widescreen and DX color are available in Mods. Fit follows the window. Turning DX color off uses the original artwork. Stock and DX play keep separate in-game saves; previous saves can be copied automatically without changing their originals. Save states belong to the current build.

The shared gbcllr engine owns the launcher, controls, Mods, native runtime, saves, builds and packaging. Game code comes from the original cartridge; DX guest code does not run.

## Source build

Initialize the pinned engine with `git submodule update --init --recursive`, then install its documented build dependencies and prepare an optimized review application:

```sh
python gbcllr/tools/package_game.py --manifest games.json --rom sml2=/owned/sml2-v1.0.gb --build-dir build --review --output dist --jobs 8
```

Windows applications include their local data reader and do not require a Python installation. Linux packaging has not been newly qualified by this migration.

Super Mario Land 2 DX artwork and presentation are by toruzz. The original DX readme is included with the engine's data resources. Nintendo owns the original game and artwork.

## License

The [MIT License](LICENSE) covers this project's original code, configuration, and documentation.
The original game, box art, and DX artwork and presentation remain the property of their respective rights holders.
Third-party components retain their own licenses and notices.
