"""Retro Switch's changes to Zelda 3 HD-2D for the Switch 2 (python3 apply.py <its source folder>), each one checked: a change whose
text isn't found stops the build, with every one that failed.

- its files (zelda3.ini, zelda3_assets.dat, saves/, msu/) in sdmc:/switch/zelda3-hd2d/, where the PC app puts them; zelda3.ini
  copied there the first time from default/ (the package's, which an update can change without touching the player's)
- no programs started (popen: the first start's ROM chooser and preparation, the developer's film): zelda3_assets.dat is made
  on the PC by the app, with the game's own hd2d/prepare.py
- the window: the whole screen, at the console's size
- the menus in French (fr.txt, in place of their German) when the console is in French, and the game's texts in French then
  (zelda3_language_fr.dat, from the player's French ROM) until another language is chosen
- speed: the console's normal clocks (never apm's FastLoad boost: it puts the GPU at its lowest clock), and Mesa's GL thread on
  (mesa_glthread: OpenGL's calls made on a thread of their own, Zink's translation to Vulkan off the game's)"""
import os
import re
import sys

root = sys.argv[1]
failed = []


def change(rel, old, new, count=1):
    p = os.path.join(root, rel)
    s = open(p, encoding='utf-8', newline='').read()
    if '\r\n' in s:  # (a file with Windows' line ends keeps them)
        old, new = old.replace('\n', '\r\n'), new.replace('\n', '\r\n')
    if s.count(old) != count:
        failed.append(f'{rel}: {old[:70]!r} found {s.count(old)} times, not {count}')
        return
    open(p, 'w', encoding='utf-8', newline='').write(s.replace(old, new))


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

# ---- speed
change('src/main.c', """int main(int argc, char** argv) {
  argc--, argv++;
""", """#ifdef __SWITCH__
// (Retro Switch) libnx's, declared here: switch.h's names clash with the game's
uint32_t appletSetCpuBoostMode(int mode);
#endif
int main(int argc, char** argv) {
  argc--, argv++;
#ifdef __SWITCH__
  {  // (Retro Switch) Mesa's own options to try, without building again: mesa.txt beside the game, a NAME=value a line
    // (GALLIUM_HUD=fps,frametime,cpu,draw-calls: Mesa's measures drawn over the picture; mesa_glthread=false: no GL thread)
    // (Windows' Notepad: a UTF-8 mark at the start, mesa.txt.txt when its extensions are hidden; spaces around =: all taken)
    FILE *f = fopen("sdmc:/switch/zelda3-hd2d/mesa.txt", "r");
    if (!f) f = fopen("sdmc:/switch/zelda3-hd2d/mesa.txt.txt", "r");
    FILE *seen = f ? fopen("sdmc:/switch/zelda3-hd2d/mesa-lu.txt", "w") : NULL;  // (what was taken: to check it)
    char line[512];
    while (f && fgets(line, sizeof(line), f)) {
      char *p = line;
      if ((unsigned char)p[0] == 0xEF && (unsigned char)p[1] == 0xBB && (unsigned char)p[2] == 0xBF) p += 3;
      p[strcspn(p, "\\r\\n")] = 0;
      while (*p == ' ' || *p == '\\t') p++;
      char *eq = strchr(p, '=');
      if (p[0] == '#' || !eq || eq == p) continue;
      char *end = eq;
      while (end > p && (end[-1] == ' ' || end[-1] == '\\t')) end--;
      *end = 0;
      char *value = eq + 1;
      while (*value == ' ' || *value == '\\t') value++;
      setenv(p, value, 1);
      if (seen) fprintf(seen, "%s=%s\\n", p, value);
    }
    if (f) fclose(f);
    if (seen) fclose(seen);
  }
  setenv("mesa_glthread", "true", 0);  // (OpenGL's calls on a thread of their own: Zink's work off the game's)
  // (No CPU boost: apm's FastLoad mode also puts the GPU at its lowest clock, and here the GPU is what is short. Normal, in
  // case an earlier start left it on.)
  appletSetCpuBoostMode(0);
#endif
""")

# ---- French: the second language of the menus, German's place
here = os.path.dirname(os.path.abspath(__file__))
fr, names = {}, {}
for line in open(os.path.join(here, 'fr.txt'), encoding='utf-8'):
    if line.startswith('#') or ' = ' not in line:
        continue
    en, f = line.rstrip('\n').split(' = ', 1)
    (names if en.startswith('@') else fr)[en.lstrip('@')] = f
    bad = set(re.sub(r'%[sd%]', '', f)) - set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:-/%.,()?+<>#=;'_! ")
    if bad:
        failed.append(f'fr.txt: {f!r}: letters the font has not: {bad}')
pair = re.compile(r'"((?:[^"\\]|\\.)*)"(\s*,\s*)"((?:[^"\\]|\\.)*)"')
seen = set()
for rel in ('hd2d/settings.cpp', 'hd2d/language.c', 'hd2d/first_start.c'):
    path = os.path.join(root, rel)
    src = open(path, encoding='utf-8', newline='').read()

    def swap(m):
        de, sep, en = m.group(1), m.group(2), m.group(3)
        if en in fr and de != en or (en in fr and en == de):
            seen.add(en)
            return f'"{fr[en]}"{sep}"{en}"'
        return m.group(0)
    out = []
    for line in src.split('\n'):
        if rel == 'hd2d/language.c' and line.lstrip().startswith('{ "') and line.count('"') >= 10:  # (kLanguages: code, sum, name, de, en)
            q = [i for i, c in enumerate(line) if c == '"']
            en = line[q[8] + 1:q[9]]
            if en in names:
                line = line[:q[6] + 1] + names[en] + line[q[7]:]
                seen.add('@' + en)
            out.append(line)
            continue
        out.append(pair.sub(swap, line) if ('T(' in line or '{ "' in line) else line)
    open(path, 'w', encoding='utf-8', newline='').write('\n'.join(out))
missing = [e for e in fr if e not in seen] + ['@' + e for e in names if '@' + e not in seen]
if missing:
    failed.append('fr.txt: not found in the game: ' + ', '.join(missing))
for en, f in fr.items():
    if len(f) > max(37, len(en)) and len(en) <= 37:
        failed.append(f'fr.txt: {f!r} is longer than 37 letters')
# the notices at the bottom of the screen (notice.cpp: words of their own)
for de, frs in (('"ESC: EINSTELLUNGEN"', '"STICK G. : REGLAGES"'), ('"EFFEKTE: AN"', '"EFFETS : OUI"'), ('"EFFEKTE: AUS"', '"EFFETS : NON"'),
                ('"LEUCHTEN: AN"', '"LUEUR : OUI"'), ('"LEUCHTEN: AUS"', '"LUEUR : NON"'), ('"3D: AUS"', '"3D : NON"'), ('"3D: AN"', '"3D : OUI"')):
    change('hd2d/notice.cpp', de, frs)
# French when the console is (its system language; SDL's locale elsewhere)
change('hd2d/settings.cpp', """  p.german = l && l->language && !strcmp(l->language, "de");""", """  p.german = l && l->language && !strcmp(l->language, "fr");  // (Retro Switch: the menus' second language is French)
#ifdef __SWITCH__
  {
    uint64_t code = 0;
    if (setInitialize() == 0) {
      if (setGetSystemLanguage(&code) == 0) p.german = ((const char *)&code)[0] == 'f' && ((const char *)&code)[1] == 'r';
      setExit();
    }
  }
#endif""")
change('hd2d/settings.cpp', """extern "C" void Hd2dSettings_Load(void) {""", """#ifdef __SWITCH__
extern "C" uint32_t setInitialize(void);  // (libnx's settings service, declared here: switch.h's names clash with the game's)
extern "C" uint32_t setGetSystemLanguage(uint64_t *code);
extern "C" void setExit(void);
#endif
extern "C" void Hd2dSettings_Load(void) {""")
# the game's texts in French with the menus, until the player chooses (2: fr, 3: fr-c, when its file is there)
change('hd2d/language.c', """  g_wanted = language > 0 && language < kLanguage_Count && Hd2dLanguage_Has(language) ? language : 0;""",
       """  if (language < 0 && g_hd2d_prefs.german) language = Hd2dLanguage_Has(2) ? 2 : 3;  // (Retro Switch)
  g_wanted = language > 0 && language < kLanguage_Count && Hd2dLanguage_Has(language) ? language : 0;""")

# ---- a test: where a picture's time goes (rs_perf.h; RS_PERF=1 or 2 in mesa.txt), to be taken out once the slowness is found
import shutil
shutil.copyfile(os.path.join(here, 'rs_perf.h'), os.path.join(root, 'hd2d', 'rs_perf.h'))
change('src/main.c', """static void DrawPpuFrameWithPerf() {""", """#include "hd2d/rs_perf.h"
int g_rs_perf, g_rs_pictures, g_rs_steps, g_rs_lines, g_rs_w, g_rs_h;
long g_rs_tris[2];
double g_rs_gpu[2], g_rs_part[7];
long g_rs_layer[3];
double g_rs_ms[kRsSlots], g_rs_last, g_rs_since, g_rs_frame_start, g_rs_worst;
static void DrawPpuFrameWithPerf() {""")
change('src/main.c', """  } else {
    ZeldaDrawPpuFrame(pixel_buffer, pitch, g_ppu_render_flags);
  }""", """  } else {
    RsPerf_Mark(kRsRest);
    ZeldaDrawPpuFrame(pixel_buffer, pitch, g_ppu_render_flags);
    RsPerf_Mark(kRsPpu);
  }""")
change('src/main.c', """    bool is_replay = ZeldaRunFrame(inputs);""", """    RsPerf_Mark(kRsRest);
    bool is_replay = ZeldaRunFrame(inputs);
    RsPerf_Mark(kRsGame), RsPerf_Step();""")
change('src/main.c', """  setenv("mesa_glthread", "true", 0);  // (OpenGL's calls on a thread of their own: Zink's work off the game's)""",
       """  setenv("mesa_glthread", "true", 0);  // (OpenGL's calls on a thread of their own: Zink's work off the game's)
  if (getenv("RS_PERF")) g_rs_perf = atoi(getenv("RS_PERF"));""")
change('src/opengl.c', '#include "hd2d/hd2d.h"\n', '#include "hd2d/hd2d.h"\n#include "hd2d/rs_perf.h"\n')
change('src/opengl.c', """  was_3d = !g_opengl_es && Hd2d_Draw(g_texture.gl_texture, g_draw_width, g_draw_height, 0, drawable_width, drawable_height);
  if (was_3d) {
    SDL_GL_SwapWindow(g_window);
    return;
  }""", """  RsPerf_Mark(kRsRest);
  was_3d = !g_opengl_es && Hd2d_Draw(g_texture.gl_texture, g_draw_width, g_draw_height, 0, drawable_width, drawable_height);
  if (was_3d) {
    RsPerf_Mark(kRsFinal);
    if (g_rs_perf == 2) glFinish(), RsPerf_Mark(kRsGpu);
    SDL_GL_SwapWindow(g_window);
    RsPerf_Mark(kRsSwap), RsPerf_Picture();
    return;
  }""")
change('hd2d/renderer.cpp', '#include "hd2d/terrain.h"\n', '#include "hd2d/terrain.h"\n#include "hd2d/rs_perf.h"\n'
       '#define RS_MARK(slot) (g_rs_perf == 2 ? glFinish() : (void)0, RsPerf_Mark(slot))  // (2: the GPU done with the step first)\n')
change('hd2d/renderer.cpp', """  const Hd2dScene &s = in_land_ ? *land_ : *Hd2dScene_Capture();""", """  RsPerf_Mark(kRsRest);
  const Hd2dScene &s = in_land_ ? *land_ : *Hd2dScene_Capture();
  RsPerf_Mark(kRsCapture);""")
change('hd2d/renderer.cpp', """  map_.Flow(s, time);
""", """  map_.Flow(s, time);
  RsPerf_Mark(kRsTerrain);
""")
change('hd2d/renderer.cpp', """  UploadSprites(s, vp, rw, rh);
""", """  UploadSprites(s, vp, rw, rh);
  RsPerf_Mark(kRsSprites), g_rs_w = rw, g_rs_h = rh;
""")
# what Mesa and Zink say of their slow paths (GL debug output, gldebug.txt), and two tries from mesa.txt: RS_PROVOKE=1 (flat values
# from a triangle's first corner: Vulkan's own way, nothing for Zink to make up), RS_SPLIT=1 (glMultiDrawArrays as single draws)
change('hd2d/renderer.cpp', '#include "hd2d/rs_perf.h"\n', '''#include "hd2d/rs_perf.h"
#include <mutex>
extern "C" void *SDL_GL_GetProcAddress(const char *proc);
static int g_rs_split;
static inline void RsMultiDraw(GLenum m, const GLint *f, const GLsizei *c, GLsizei n) {
  if (!g_rs_split) return glMultiDrawArrays(m, f, c, n);
  for (GLsizei i = 0; i < n; i++)
    if (c[i] > 0) glDrawArrays(m, f[i], c[i]);
}
#undef glMultiDrawArrays
#define glMultiDrawArrays RsMultiDraw
static GLuint rs_query[2], rs_stamp[7];
static bool rs_stamped[7], rs_in_scene;
static void (GL_APIENTRY *rs_counter)(GLuint, GLenum);
static void (GL_APIENTRY *rs_get64)(GLuint, GLenum, uint64_t *);
static void RsPart(int k) {  // (RS_PERF=2) the GPU's clock once the scene's draws so far are done (GL_TIMESTAMP)
  if (!rs_in_scene || !rs_counter) return;
  rs_counter(rs_stamp[k], 0x8E28), rs_stamped[k] = true;
}
static void RsGpuBegin(int i) {  // (RS_PERF=2) the GPU's own time for some draws: a timer query, read once they are done
  if (g_rs_perf < 2) return;
  if (!rs_query[0]) {
    glGenQueries(2, rs_query), glGenQueries(7, rs_stamp);
    rs_counter = (void (GL_APIENTRY *)(GLuint, GLenum))SDL_GL_GetProcAddress("glQueryCounter");
    rs_get64 = (void (GL_APIENTRY *)(GLuint, GLenum, uint64_t *))SDL_GL_GetProcAddress("glGetQueryObjectui64v");
    if (!rs_get64) rs_counter = nullptr;
  }
  glBeginQuery(0x88BF, rs_query[i]);  // GL_TIME_ELAPSED
  if (i == 1) rs_in_scene = true, RsPart(0);
}
static void RsGpuEnd(int i) {
  if (g_rs_perf < 2) return;
  glEndQuery(0x88BF), glFinish();
  GLuint ns = 0;
  glGetQueryObjectuiv(rs_query[i], GL_QUERY_RESULT, &ns);
  g_rs_gpu[i] += ns / 1e6;
  if (i != 1) return;
  rs_in_scene = false;
  uint64_t before = 0, t = 0;
  for (int k = 0; k < 7; k++) {
    if (!rs_stamped[k]) continue;
    rs_get64(rs_stamp[k], GL_QUERY_RESULT, &t), rs_stamped[k] = false;
    if (k) g_rs_part[k] += (t - before) / 1e6;
    before = t;
  }
}
static void GL_APIENTRY RsGlSays(GLenum source, GLenum type, GLuint id, GLenum severity, GLsizei length, const GLchar *msg, const void *) {
  static std::mutex m;
  static std::vector<std::string> seen;
  std::lock_guard<std::mutex> hold(m);
  const std::string what(msg, length >= 0 ? (size_t)length : strlen(msg));
  for (const auto &w : seen) if (w.compare(0, 60, what, 0, 60) == 0) return;  // (each kind once)
  if (seen.size() >= 80) return;
  seen.push_back(what);
  if (FILE *f = fopen("sdmc:/switch/zelda3-hd2d/gldebug.txt", "a")) fprintf(f, "[%x %x %x] %s\\n", type, severity, id, what.c_str()), fclose(f);
}
static void RsGlStart() {
  if (!g_rs_perf) return;
  g_rs_split = getenv("RS_SPLIT") && atoi(getenv("RS_SPLIT"));
  if (FILE *f = fopen("sdmc:/switch/zelda3-hd2d/gldebug.txt", "w")) {
    GLint n = 0;
    glGetIntegerv(GL_NUM_EXTENSIONS, &n);
    fprintf(f, "%s | %s | %s | %d extensions | RS_PROVOKE %s, RS_SPLIT %d, RS_DYNAMIC %s\\n", (const char *)glGetString(GL_VENDOR), (const char *)glGetString(GL_RENDERER),
            (const char *)glGetString(GL_VERSION), n, getenv("RS_PROVOKE") ? getenv("RS_PROVOKE") : "-", g_rs_split,
            getenv("RS_DYNAMIC") ? "1" : "-");
    for (GLint i = 0; i < n; i++) {
      const char *e = (const char *)glGetStringi(GL_EXTENSIONS, i);
      if (e && (strstr(e, "provoking") || strstr(e, "multi_draw") || strstr(e, "debug") || strstr(e, "vertex_attrib_binding"))) fprintf(f, "  %s\\n", e);
    }
    fclose(f);
  }
  if (getenv("RS_PROVOKE") && atoi(getenv("RS_PROVOKE")))
    if (auto pv = (void (GL_APIENTRY *)(GLenum))SDL_GL_GetProcAddress("glProvokingVertex")) pv(0x8E4D);  // GL_FIRST_VERTEX_CONVENTION
  if (glDebugMessageCallback) {
    glEnable(0x92E0);  // GL_DEBUG_OUTPUT (not synchronous: the GL thread stays)
    glDebugMessageCallback(RsGlSays, nullptr);
  }
}
''')
change('hd2d/renderer.cpp', """void Renderer::Init() {
  ready_ = true;
""", """void Renderer::Init() {
  ready_ = true;
  RsGlStart();
""")
# RS_NOGRASS=1 in mesa.txt: the scene without its high grass (each blade its own triangles), to see what they cost the GPU
change('hd2d/shaders.h', """uniform float uTime; uniform vec3 uLinkAt;
""", """uniform float uTime; uniform vec3 uLinkAt; uniform float uRsNoGrass;
""")
change('hd2d/shaders.h', """  bool blade = aMat > 1.2 && aMat < 1.3;
""", """  bool blade = aMat > 1.2 && aMat < 1.3;
  if (blade && uRsNoGrass > 0.5) { gl_Position = vec4(2, 2, 2, 1); return; }  // (Retro Switch, a test)
""")
# the terrain's vertices in the GPU's own memory: GL_STATIC_DRAW. They change only when the area does (glBufferSubData copies
# then); GL_DYNAMIC_DRAW let Zink put them in memory the CPU can write and the GPU reads slowly, every picture, twice.
# (The GPU's own timer: the vertices cost, not the pixels; 4 times fewer pixels saved 8 ms of 68.) RS_DYNAMIC=1: as before.
change('hd2d/renderer.cpp', """    glBufferData(GL_ARRAY_BUFFER, v.size() * sizeof(Vertex), v.data(), GL_DYNAMIC_DRAW);""",
       """    glBufferData(GL_ARRAY_BUFFER, v.size() * sizeof(Vertex), v.data(), getenv("RS_DYNAMIC") ? GL_DYNAMIC_DRAW : GL_STATIC_DRAW);""")
# the shadow map's size from mesa.txt (RS_SHADOW), and the triangles each pass sends
change('hd2d/renderer.cpp', "const int kShadowSize = 2048;\n", "#define kShadowSize RsPerf_ShadowSize()  // (Retro Switch: RS_SHADOW in mesa.txt, 2048 the game's own)\n")
change('hd2d/renderer.cpp', """  if (nowhere_) std::fill(count, count + Terrain::kLayers, 0);
""", """  if (nowhere_) std::fill(count, count + Terrain::kLayers, 0);
  if (g_rs_perf) for (int i = 0; i < Terrain::kLayers; i++) g_rs_tris[&sh == scene_sh_] += count[i] / 3;
  if (g_rs_perf && &sh == scene_sh_) for (int i = 0; i < Terrain::kLayers; i++) g_rs_layer[i] += count[i] / 3;
""")
change('hd2d/renderer.cpp', """      count[2] = 0;
    }
    glMultiDrawArrays(GL_TRIANGLES, first, count, Terrain::kLayers);
    DrawSprites(&sh == scene_sh_);
    if (&sh == scene_sh_) DrawCloak(sh);
    if (open) DrawFront(sh, first, count), glDisable(GL_STENCIL_TEST);
    if (&sh == scene_sh_) LookForLink(sh);
    return;""", """      count[2] = 0;
    }
    RsPart(1);
    glMultiDrawArrays(GL_TRIANGLES, first, count, Terrain::kLayers);
    RsPart(2);
    DrawSprites(&sh == scene_sh_);
    RsPart(3);
    if (&sh == scene_sh_) DrawCloak(sh);
    RsPart(4);
    if (open) DrawFront(sh, first, count), glDisable(GL_STENCIL_TEST);
    RsPart(5);
    if (&sh == scene_sh_) LookForLink(sh);
    RsPart(6);
    return;""")
change('hd2d/renderer.cpp', """  sh.Set("uSouth", 0.0f), glDisable(GL_STENCIL_TEST);
}""", """  sh.Set("uSouth", 0.0f), glDisable(GL_STENCIL_TEST);
  RsPart(6);
}""")
change('hd2d/renderer.cpp', """  // 2. scene
""", """  RsGpuEnd(0);
  RS_MARK(kRsShadow);
  // 2. scene
""")
change('hd2d/renderer.cpp', """  glClear(GL_DEPTH_BUFFER_BIT);
  shadow_sh_->Use()""", """  glClear(GL_DEPTH_BUFFER_BIT);
  RsGpuBegin(0);
  shadow_sh_->Use()""")
change('hd2d/renderer.cpp', """  SetLamps(*scene_sh_);
  MoveCloak(s, time, dt);
""", """  SetLamps(*scene_sh_);
  MoveCloak(s, time, dt);
  RsGpuBegin(1);
""")
change('hd2d/renderer.cpp', """  RsGpuBegin(1);
""", """  RsGpuBegin(1);
  scene_sh_->Set("uRsNoGrass", g_rs_perf && getenv("RS_NOGRASS") && atoi(getenv("RS_NOGRASS")) ? 1.0f : 0.0f);
""")
for old, slot in (("  DrawGeometry(*scene_sh_);\n  if (shades_) {", "kRsScene"),
                  ("  if (Hd2d_Shows(kHd2dFx_Water) && !s.nowhere) DrawMirror(vp, eye, fwd, time, rw, rh);\n", "kRsFigures"),
                  ("  if (s.rain) DrawRain(vp, at, time, rw, rh);\n", "kRsMirror"),
                  ("  const Vec3 tint{ std::pow(day_.tint[0], 2.2f)", "kRsRain"),
                  ("  DrawSmoke(vp, eye, fwd, ground, time, rw, rh);\n", "kRsEffects"),
                  ("  // 3. post processing\n", "kRsSmoke"),
                  ("  glBindTexture(GL_TEXTURE_2D, scene_color_), glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, coarse && !filters_", "kRsPost")):
    if old.startswith("  DrawGeometry"):
        change('hd2d/renderer.cpp', old, "  DrawGeometry(*scene_sh_);\n  RsGpuEnd(1);\n  RS_MARK(kRsScene);\n  if (shades_) {")
    else:
        change('hd2d/renderer.cpp', old, f"  RS_MARK({slot});\n" + old)


# ---- speed: what hides Link (DrawFront: the terrain three more times, depth, stencil, then see-through) only from the map rows
# around him. Only there can something stand between him and the camera (it looks from the south): north of him nothing hides
# him, and what hides him is drawn from the map's pixels over him, lifted. The GPU's own timer, before Link's house in the rain:
# the scene 23 ms, then 47 ms more for this, on the whole view. (RS_FULLFRONT=1 in mesa.txt: the whole view as before.)
change('hd2d/renderer.cpp', """static void RsPart(int k) {""", """static float rs_link_y;  // (the map row Link stands on, for DrawFront)
static void RsPart(int k) {""")
change('hd2d/renderer.cpp', """  scene_sh_->Set("uLinkAt", Vec3{ s.focus_x, ground, s.focus_y }),""",
       """  rs_link_y = s.focus_y;
  scene_sh_->Set("uLinkAt", Vec3{ s.focus_x, ground, s.focus_y }),""")
change('hd2d/renderer.cpp', """    if (open) DrawFront(sh, first, count), glDisable(GL_STENCIL_TEST);""", """    if (open && !getenv("RS_FULLFRONT")) {  // (Retro Switch) only the rows around Link
      GLint near_first[Terrain::kLayers];
      GLsizei near_count[Terrain::kLayers];
      for (int i = 0; i < Terrain::kLayers; i++) {
        terrain_.Rows(i, std::max(view_top_, rs_link_y - 64), std::min(view_bottom_, rs_link_y + 128), &near_first[i], &near_count[i]);
        if (!count[i]) near_count[i] = 0;  // (the trees of the woods, drawn before; and nowhere)
      }
      DrawFront(sh, near_first, near_count), glDisable(GL_STENCIL_TEST);
    } else if (open) DrawFront(sh, first, count), glDisable(GL_STENCIL_TEST);""")

if failed:
    sys.exit('apply.py:\n  ' + '\n  '.join(failed))
print('apply.py: Retro Switch changes applied')
