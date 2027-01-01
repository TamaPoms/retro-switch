#!/bin/bash
set -eu
mkdir -p SD/switch/Triforge/mods
for m in Sprint Rayon Nage Reserve; do
 dotnet build "Modules/$m/$m.csproj" -m:1 -c Release
 cp "Modules/$m/bin/Release/net10.0/$m.dll" SD/switch/Triforge/mods/
done
