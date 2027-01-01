from pathlib import Path
import json,sys
Path(sys.argv[1]).write_text('static const char *frag04=\n'+'\n'.join(json.dumps(s) for s in Path('effects.frag').read_text().splitlines(True))+';\n')
