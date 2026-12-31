// Retro Switch: where a picture's time goes on the Switch 2 (a test, asked for: RS_PERF=1 in mesa.txt, or 2 to also wait for the
// GPU at the end of each step of the 3D, glFinish: then each step's time is its own, the CPU's and the GPU's). Every 3 seconds a line in sdmc:/switch/zelda3-hd2d/perf.txt: the milliseconds a picture of each step.
// Copied into hd2d/ by apply.py; to be taken out once the slowness is found.
#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { kRsGame, kRsPpu, kRsCapture, kRsTerrain, kRsSprites, kRsShadow, kRsScene, kRsFigures, kRsMirror, kRsRain, kRsEffects, kRsSmoke,
       kRsPost, kRsFinal, kRsGpu, kRsSwap, kRsRest, kRsSlots };
extern int g_rs_perf;  // 0 off, 1 on, 2 with glFinish
extern double g_rs_ms[kRsSlots], g_rs_last, g_rs_since, g_rs_frame_start, g_rs_worst;
extern int g_rs_pictures, g_rs_steps, g_rs_lines;
extern long g_rs_tris[2];   // triangles sent: the shadow map's, the scene's
extern int g_rs_w, g_rs_h;  // the size of the 3D scene, in pixels
extern double g_rs_gpu[2];   // (RS_PERF=2) the GPU's own time, timer queries: the shadow map's draws, the scene's
extern double g_rs_part[7];  // (RS_PERF=2) the scene's draws, GPU time of each part: see renderer.cpp's RsPart
extern long g_rs_layer[3];   // the scene's triangles of each layer: the lawn around the map, the ground, the objects
extern long g_rs_draws;      // the pieces of terrain drawn (glMultiDrawArrays' draws), what is seen
static inline int RsPerf_ShadowSize(void) {  // RS_SHADOW in mesa.txt: the shadow map's side (512 to 4096, 2048 the game's own)
  static int n;
  if (!n) n = getenv("RS_SHADOW") && atoi(getenv("RS_SHADOW")) >= 256 && atoi(getenv("RS_SHADOW")) <= 4096 ? atoi(getenv("RS_SHADOW")) : 2048;
  return n;
}
static inline double RsPerf_Now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}
static inline void RsPerf_Mark(int slot) {  // the time since the last mark, to this step
  if (!g_rs_perf) return;
  const double now = RsPerf_Now();
  if (g_rs_last > 0) g_rs_ms[slot] += now - g_rs_last;
  g_rs_last = now;
}
static inline void RsPerf_Step(void) { if (g_rs_perf) g_rs_steps++; }
static inline void RsPerf_Picture(void) {  // a picture shown (after its swap)
  if (!g_rs_perf) return;
  const double now = RsPerf_Now();
  if (g_rs_frame_start > 0 && now - g_rs_frame_start > g_rs_worst) g_rs_worst = now - g_rs_frame_start;
  g_rs_frame_start = now;
  g_rs_pictures++;
  if (g_rs_since == 0) g_rs_since = now;
  if (now - g_rs_since < 3000 || !g_rs_pictures) return;
  static const char *names[kRsSlots] = {"jeu", "ppu", "capture", "terrain+carte", "lumieres+sprites", "ombres", "scene",
                                        "figures", "reflets", "pluie+poussiere", "effets", "fumee", "post", "image finale",
                                        "attente GPU", "swap", "reste"};
  FILE *f = g_rs_lines < 200 ? fopen("sdmc:/switch/zelda3-hd2d/perf.txt", g_rs_lines ? "a" : "w") : NULL;
  if (f) {
    fprintf(f, "%.1f s : %d images (%.1f i/s), %d pas du jeu, image la plus longue %.0f ms | ms par image :", (now - g_rs_since) / 1000,
            g_rs_pictures, g_rs_pictures * 1000.0 / (now - g_rs_since), g_rs_steps, g_rs_worst);
    for (int i = 0; i < kRsSlots; i++) fprintf(f, " %s %.1f%s", names[i], g_rs_ms[i] / g_rs_pictures, i + 1 < kRsSlots ? "," : "");
    fprintf(f, " | scene %dx%d, ombres %d, triangles par image : ombres %ldk, scene %ldk | GPU seul : ombres %.1f, scene %.1f\n", g_rs_w, g_rs_h,
            RsPerf_ShadowSize(), g_rs_tris[0] / g_rs_pictures / 1000, g_rs_tris[1] / g_rs_pictures / 1000, g_rs_gpu[0] / g_rs_pictures,
            g_rs_gpu[1] / g_rs_pictures);
    if (g_rs_perf >= 2)
      fprintf(f, "    scene, GPU : bois %.1f, decor %.1f, figures %.1f, cape %.1f, devant %.1f, link/piece %.1f | triangles : pelouse %ldk, sol %ldk, objets %ldk | dessins %ld\n",
              g_rs_part[1] / g_rs_pictures, g_rs_part[2] / g_rs_pictures, g_rs_part[3] / g_rs_pictures, g_rs_part[4] / g_rs_pictures,
              g_rs_part[5] / g_rs_pictures, g_rs_part[6] / g_rs_pictures, g_rs_layer[0] / g_rs_pictures / 1000, g_rs_layer[1] / g_rs_pictures / 1000,
              g_rs_layer[2] / g_rs_pictures / 1000, g_rs_draws / g_rs_pictures);
    fclose(f);
    g_rs_lines++;
  }
  for (int i = 0; i < kRsSlots; i++) g_rs_ms[i] = 0;
  g_rs_tris[0] = g_rs_tris[1] = 0, g_rs_gpu[0] = g_rs_gpu[1] = 0;
  for (int i = 0; i < 7; i++) g_rs_part[i] = 0;
  g_rs_layer[0] = g_rs_layer[1] = g_rs_layer[2] = 0, g_rs_draws = 0;
  g_rs_pictures = g_rs_steps = 0, g_rs_since = now, g_rs_worst = 0;
}
#ifdef __cplusplus
}
#endif
