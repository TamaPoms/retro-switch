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
long g_rs_layer[3], g_rs_draws;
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
      rs_in_window = !getenv("RS_FULLFRONT2");
      DrawFront(sh, near_first, near_count), glDisable(GL_STENCIL_TEST);
      rs_in_window = false;
    } else if (open) DrawFront(sh, first, count), glDisable(GL_STENCIL_TEST);""")


# ---- speed: only the parts of the terrain the camera can see (and, for the shadow map, the sun). The game draws every map row of
# a band 820 rows high, each over the whole width of the area, twice (shadows, scene): about 200k triangles before Link's house,
# where the GPU takes 23 ms for the scene and 10 for the shadows, for each vertex it reads. The vertices are cut in pieces of 128
# triangles, each with the box around it (wider by what the vertex shader moves: cards leaning back, wind); a piece is drawn
# only when its box is in the view. RS_NOCULL=1 in mesa.txt: all of them as before.
change('hd2d/renderer.cpp', """void Renderer::DrawGeometry(const Shader &sh) {""", """// (Retro Switch) the pieces of the terrain, and what can see them
struct RsChunk { float lo[3], hi[3]; };
enum { kRsChunk = 384 };
static std::vector<RsChunk> rs_chunks;
static const std::vector<Vertex> *rs_verts;
static Mat4 rs_vp, rs_light;
static const Mat4 *rs_cull, *rs_cull_next;  // the view to cull with in this DrawGeometry, null: everything
static Vec3 rs_sun;            // towards the sun: a shadow falls the other way
static float rs_win[4];        // Link's window, where things before him are seen through: its middle and half size, in -1..1
static bool rs_in_window;      // (DrawFront: only what is in it counts)
static int rs_cull_off = -1;
static void RsChunkBox(size_t c) {
  const std::vector<Vertex> &v = *rs_verts;
  float lo[3] = { 1e30f, 1e30f, 1e30f }, hi[3] = { -1e30f, -1e30f, -1e30f }, lean = 0, sway = 0;
  for (size_t i = c * kRsChunk, end = std::min(v.size(), (c + 1) * (size_t)kRsChunk); i < end; i++) {
    const float p[3] = { v[i].x, v[i].y * kStretch, v[i].z };
    for (int a = 0; a < 3; a++) lo[a] = std::min(lo[a], p[a]), hi[a] = std::max(hi[a], p[a]);
    lean = std::max(lean, std::fabs(v[i].lean));
    if (v[i].material < 0) sway = std::max(sway, -v[i].material * 2.5f);  // bushes in the wind
    if ((v[i].material > 1.2f && v[i].material < 1.3f) || (v[i].material > 1.35f && v[i].material < 1.45f))
      sway = std::max(sway, std::fabs(v[i].nx) * 4 + 2);  // blades of grass, flames
  }
  const float m = 16 + 1.2f * lean * kStretch + sway;
  for (int a = 0; a < 3; a++) rs_chunks[c].lo[a] = lo[a] - m, rs_chunks[c].hi[a] = hi[a] + m;
}
static void RsChunksAll(const std::vector<Vertex> &v) {
  rs_verts = &v, rs_chunks.assign((v.size() + kRsChunk - 1) / kRsChunk, RsChunk{});
  for (size_t c = 0; c < rs_chunks.size(); c++) RsChunkBox(c);
}
static void RsChunksAt(const std::vector<Vertex> &v, int from, int to) {  // vertices changed in place
  if (rs_verts != &v || rs_chunks.size() != (v.size() + kRsChunk - 1) / kRsChunk) return RsChunksAll(v);
  for (int c = from / kRsChunk; c * kRsChunk < to; c++) RsChunkBox(c);
}
static bool RsSeen(const RsChunk &k, const Mat4 &m, const float *win = nullptr) {  // not all eight corners beyond the same side
  const float x0 = win ? win[0] - win[2] : -1, x1 = win ? win[0] + win[2] : 1, y0 = win ? win[1] - win[3] : -1, y1 = win ? win[1] + win[3] : 1;
  int out[4] = { 0, 0, 0, 0 };
  for (int c = 0; c < 8; c++) {
    const float x = c & 1 ? k.hi[0] : k.lo[0], y = c & 2 ? k.hi[1] : k.lo[1], z = c & 4 ? k.hi[2] : k.lo[2];
    const float cx = m.m[0] * x + m.m[4] * y + m.m[8] * z + m.m[12], cy = m.m[1] * x + m.m[5] * y + m.m[9] * z + m.m[13];
    const float cw = m.m[3] * x + m.m[7] * y + m.m[11] * z + m.m[15];
    if (cw <= 0) return true;  // (behind the camera: kept)
    out[0] += cx < x0 * cw, out[1] += cx > x1 * cw, out[2] += cy < y0 * cw, out[3] += cy > y1 * cw;
  }
  return out[0] < 8 && out[1] < 8 && out[2] < 8 && out[3] < 8;
}
static bool RsCasts(const RsChunk &k) {  // in the sun's view, and its shadow (the box drawn out along the light, down to the ground) in the camera's
  if (!RsSeen(k, rs_light)) return false;
  const float t = std::min((k.hi[1] - k.lo[1] + 48) / std::max(rs_sun.y, 0.25f), 480.0f);
  RsChunk far = k;
  far.lo[0] = std::min(k.lo[0], k.lo[0] - rs_sun.x * t), far.hi[0] = std::max(k.hi[0], k.hi[0] - rs_sun.x * t);
  far.lo[1] = std::min(k.lo[1], k.lo[1] - rs_sun.y * t), far.hi[1] = std::max(k.hi[1], k.hi[1] - rs_sun.y * t);
  far.lo[2] = std::min(k.lo[2], k.lo[2] - rs_sun.z * t), far.hi[2] = std::max(k.hi[2], k.hi[2] - rs_sun.z * t);
  return RsSeen(far, rs_vp);
}
static void RsDrawRanges(const GLint *first, const GLsizei *count, GLsizei n) {  // glMultiDrawArrays of the terrain, what is seen
  if (rs_cull_off < 0) rs_cull_off = getenv("RS_NOCULL") ? 1 : 0;
  if (!rs_cull || rs_cull_off || !rs_verts) return glMultiDrawArrays(GL_TRIANGLES, first, count, n);
  static std::vector<GLint> f;
  static std::vector<GLsizei> c;
  f.clear(), c.clear();
  for (GLsizei r = 0; r < n; r++) {
    const GLint a = first[r], b = first[r] + count[r];
    if (count[r] <= 0) continue;
    if (b > (GLint)rs_verts->size()) { f.push_back(a), c.push_back(count[r]); continue; }
    const size_t mine = f.size();  // (pieces of this range are joined, never with another's: its triangles start at its own first)
    for (GLint k = a / kRsChunk; k * kRsChunk < b; k++) {
      const RsChunk &box = rs_chunks[k];
      if (rs_cull == &rs_light ? !RsCasts(box) : !RsSeen(box, *rs_cull, rs_in_window ? rs_win : nullptr)) continue;
      GLint s = std::max(a, k * kRsChunk), e = std::min(b, (k + 1) * kRsChunk);
      s = a + (s - a) / 3 * 3, e = std::min(b, a + (e - a + 2) / 3 * 3);  // whole triangles of this range
      if (f.size() > mine && f.back() + c.back() >= s) c.back() = std::max(f.back() + c.back(), e) - f.back();
      else f.push_back(s), c.push_back(e - s);
    }
  }
  if (!f.empty()) glMultiDrawArrays(GL_TRIANGLES, f.data(), c.data(), (GLsizei)f.size());
  g_rs_draws += (long)f.size();
}

void Renderer::DrawGeometry(const Shader &sh) {
  rs_cull = terrain_.indoors() ? nullptr : rs_cull_next, rs_cull_next = nullptr;  // (rooms: small, and already fast)""")
change('hd2d/renderer.cpp', """      if (!nowhere_ && !from.empty()) glMultiDrawArrays(GL_TRIANGLES, from.data(), many.data(), (GLsizei)from.size());""",
       """      if (!nowhere_ && !from.empty()) RsDrawRanges(from.data(), many.data(), (GLsizei)from.size());""")
change('hd2d/renderer.cpp', """    RsPart(1);
    glMultiDrawArrays(GL_TRIANGLES, first, count, Terrain::kLayers);""", """    RsPart(1);
    RsDrawRanges(first, count, Terrain::kLayers);""")
change('hd2d/renderer.cpp', """    sh.Set("uFront", front), glMultiDrawArrays(GL_TRIANGLES, first, count, Terrain::kLayers);""",
       """    sh.Set("uFront", front), RsDrawRanges(first, count, Terrain::kLayers);""")
change('hd2d/renderer.cpp', """      for (const auto &c : changed) glBufferSubData(GL_ARRAY_BUFFER, c.first * sizeof(Vertex), (c.second - c.first) * sizeof(Vertex), terrain_.vertices().data() + c.first);""",
       """      for (const auto &c : changed) glBufferSubData(GL_ARRAY_BUFFER, c.first * sizeof(Vertex), (c.second - c.first) * sizeof(Vertex), terrain_.vertices().data() + c.first);
      for (const auto &c : changed) RsChunksAt(terrain_.vertices(), c.first, c.second);""")
change('hd2d/renderer.cpp', """    glBufferData(GL_ARRAY_BUFFER, v.size() * sizeof(Vertex), v.data(), getenv("RS_DYNAMIC") ? GL_DYNAMIC_DRAW : GL_STATIC_DRAW);""",
       """    glBufferData(GL_ARRAY_BUFFER, v.size() * sizeof(Vertex), v.data(), getenv("RS_DYNAMIC") ? GL_DYNAMIC_DRAW : GL_STATIC_DRAW);
    RsChunksAll(v);""")
change('hd2d/renderer.cpp', """  DrawGeometry(*shadow_sh_);
  DrawKeyShadows();""", """  rs_vp = vp, rs_light = light, rs_sun = sun, rs_cull_next = &rs_light;
  DrawGeometry(*shadow_sh_);
  DrawKeyShadows();""")
change('hd2d/renderer.cpp', """  DrawGeometry(*scene_sh_);
  RsGpuEnd(1);""", """  rs_vp = vp, rs_cull_next = &rs_vp;
  DrawGeometry(*scene_sh_);
  RsGpuEnd(1);""")

# (Retro Switch) where Link's window is, for DrawFront's pieces
change('hd2d/renderer.cpp', """    scene_sh_->Set("uWindow", Vec3{ (px / w * 0.5f + 0.5f) * rw, (py / w * 0.5f + 0.5f) * rh, 34 * rh / (2 * half_h) });""",
       """    scene_sh_->Set("uWindow", Vec3{ (px / w * 0.5f + 0.5f) * rw, (py / w * 0.5f + 0.5f) * rh, 34 * rh / (2 * half_h) });
    rs_win[0] = px / w, rs_win[1] = py / w, rs_win[2] = 1.25f * 2 * (34 * rh / (2 * half_h)) / rw, rs_win[3] = 1.25f * 2 * (34 * rh / (2 * half_h)) / rh;""")

# ---- (a test) the rooms black but for their furniture, on the Switch 2: RS_ROOMFLAT=1 draws them without the room's own passes
# (the stencil ones), RS_D32=1 gives the scene a GL_DEPTH32F_STENCIL8 depth instead of GL_DEPTH24_STENCIL8
change('hd2d/renderer.cpp', """  const bool room = &sh == scene_sh_ && terrain_.indoors() && !nowhere_;""",
       """  const bool room = &sh == scene_sh_ && terrain_.indoors() && !nowhere_ && !getenv("RS_ROOMFLAT");""")
change('hd2d/renderer.cpp', """    glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH24_STENCIL8, rw, rh, 0, GL_DEPTH_STENCIL, GL_UNSIGNED_INT_24_8, nullptr);""",
       """    if (getenv("RS_D32")) glTexImage2D(GL_TEXTURE_2D, 0, 0x8CAD, rw, rh, 0, GL_DEPTH_STENCIL, 0x8DAD, nullptr);  // GL_DEPTH32F_STENCIL8
    else glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH24_STENCIL8, rw, rh, 0, GL_DEPTH_STENCIL, GL_UNSIGNED_INT_24_8, nullptr);""")

if failed:
    sys.exit('apply.py:\n  ' + '\n  '.join(failed))
print('apply.py: Retro Switch changes applied')
