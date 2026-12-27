"""Retro Switch's cheats put into a checkout of NX2 BreRun (its tag v1.2): the files of port/brerun/cheats/ copied into its src/,
and the few places of BreRun's own sources that reach them changed, each where it is now (a change that no longer matches stops
the build: BreRun changed there)."""
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
brerun = Path(sys.argv[1])
cheats = here / 'cheats'
if not cheats.is_dir():
    print('apply.py: no cheats yet, BreRun built as it is')
    sys.exit(0)
