"""Retro Switch's changes to Zelda 3 HD-2D for the Switch 2 (python3 apply.py <its source folder>), each one checked: a change whose
text isn't found stops the build, with every one that failed.

- its files (zelda3.ini, zelda3_assets.dat, saves/, msu/) in sdmc:/switch/zelda3-hd2d/, where the PC app puts them; zelda3.ini
  copied there the first time from default/ (the package's, which an update can change without touching the player's)
- no programs started (popen: the first start's ROM chooser and preparation, the developer's film): zelda3_assets.dat is made
  on the PC by the app, with the game's own hd2d/prepare.py
- the window: the whole screen, at the console's size"""
import os
import sys

root = sys.argv[1]
failed = []


def change(rel, old, new, count=1):
    p = os.path.join(root, rel)
    s = open(p, encoding='utf-8').read()
    if s.count(old) != count:
        failed.append(f'{rel}: {old[:70]!r} found {s.count(old)} times, not {count}')
        return
    open(p, 'w', encoding='utf-8').write(s.replace(old, new))


HOME = 'sdmc:/switch/zelda3-hd2d'

change('src/main.c', """static void SwitchDirectory() {
  char buf[4096];
""", f"""static void SwitchDirectory() {{
  char buf[4096];
#ifdef __SWITCH__
  if (UseFolder("{HOME}", "{HOME}/default/")) return;  // (Retro Switch: where the PC app puts its files; zelda3.ini the first time)
#endif
""")

change('hd2d/first_start.c', """#define Open(command) popen(command, "r")
#define Close pclose""", """#ifdef __SWITCH__  // (Retro Switch: no other program on the console; the PC app makes zelda3_assets.dat)
#define Open(command) ((void)(command), (FILE *)NULL)
#define Close(f) ((void)(f), 1)
#else
#define Open(command) popen(command, "r")
#define Close pclose
#endif""")

change('hd2d/dev.c', """  g_film = popen(text, "w");""", """#ifdef __SWITCH__
  g_film = NULL;
#else
  g_film = popen(text, "w");
#endif""")
change('hd2d/dev.c', """  if (g_film) pclose(g_film), fclose(g_film_sound);""", """#ifndef __SWITCH__
  if (g_film) pclose(g_film), fclose(g_film_sound);
#endif""")

if failed:
    sys.exit('apply.py:\n  ' + '\n  '.join(failed))
print('apply.py: Retro Switch changes applied')
