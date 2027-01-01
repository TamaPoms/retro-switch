# What Triforge for the Switch 2 is built from (sourced by build_runtime.sh and build_ci.sh).
# The game: Lejiww/Triforge (MIT), the C# port of A Link to the Past; no game data in it (the player's ROM makes that).
TRIFORGE_REPO=https://github.com/Lejiww/Triforge
TRIFORGE_REF=3b2876dfbe6a8295d3ec12c610bcd270df1e231f   # Triforge 1.15.0 (2027-01-01)
# The host and the runtime's patches: silver115/PKForge-Switch2 (GPL-3.0), branch source, its switch2/ folder.
PKFORGE_REPO=https://github.com/silver115/PKForge-Switch2
PKFORGE_REF=0a852a973c24dfcbd1c67b0ba271f3f3ee878e33
# The pins PKForge's switch2/README.md gives for these two:
MONONX_REPO=https://github.com/exelix11/mono-nx
MONONX_REF=285b277de16711344126cd90c2a21cfbd0d5d714
RUNTIME_REPO=https://github.com/dotnet/runtime
RUNTIME_REF=v10.0.15
# The runtime is built once per change of what goes into it (triforge.yml keeps it as the release triforge-runtime-<key>).
RUNTIME_KEY=$(cat "$HERE/pins.sh" "$HERE/build_runtime.sh" "$HERE/host/runtime-jumptable.diff" | sed -n '/^TRIFORGE_/!p' | sha256sum | cut -c1-12)
