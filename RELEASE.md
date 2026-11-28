# Native Windows release packaging

The manual **Native Windows package** workflow builds the pinned GBCLLR SML2
consumer, then stages one Windows ZIP. It uploads a verified package artifact;
it does not publish a GitHub release. Native Linux/macOS release automation is
not qualified by this workflow.

Maintainer build inputs stay private: the exact original image in `games.json`
and the qualified F18 presentation header/manifest. The workflow retains the
`SML2_ROM_B64` input secret and accepts an HTTPS presentation archive URL plus
its SHA256. The archive must contain exactly `sml2_color_data.hpp` and
`sml2_color_data.json` at its root. Their format, donor identity and qualified
header hash are checked before compilation. No original image is modified.

For the equivalent local route, initialize the pinned submodules and use the
supported native CMake entry point:

```powershell
cmake --fresh -S . -B build-native -G Ninja -DCMAKE_BUILD_TYPE=Release `
  -DGAME=sml2 -DGBCLLR_ROM="/path/to/original/game.gb" `
  -DGBCLLR_SML2_COLOR_DATA="/path/to/qualified/f18" `
  -DGBCLLR_HLE_ONLY=ON -DBUILD_TESTING=OFF
cmake --build build-native --target game-launchers --parallel 2
python scripts/package_native.py package --build build-native --engine gbcllr `
  --tools "C:/msys64/mingw64/bin" --rom "/path/to/original/game.gb" `
  --version 0.2.0 --output release-stage
```

The packager requires SML2 as the producer's primary image and the exact pinned
engine. A combined QA executable with another primary image is not a SML2
release producer. It checks the native service selections, original-image
identity, title artwork, runtime DLL closure, dynamically loaded graphics
libraries, dependency licenses, font/art notices and DX attribution. It runs
a copy with a clean PATH and the original-image noninteractive interface,
requiring native execution and zero fallback.

The ZIP contains the native runtime, shared launcher assets, SML2's native mod
package, input-free Play launchers and notices. Source-build launchers' private
image/tool paths are replaced with an input-free configuration. Players choose
the original image in the shared launcher; no BIOS is required. Per-game native
saves and settings remain in the player's profile and are never packaged.

Original images, firmware, generated source, path caches and player data are
rejected from the staged payload. The original-image content guard also rejects
a renamed cartridge file. ZIP names use portable `/` separators, and payload
hashes and archive integrity are checked after writing. The output is
`release-stage/SuperMarioLand2Recomp-windows-x64-v<version>.zip`; staging and
verification copies remain outside delivery directories. Keep only one verified
current archive when delivering a replacement, preserving native saves/settings.
