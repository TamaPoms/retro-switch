// ra_settings.h: the settings offered, and the files they're kept in. The keys and values are RetroArch's and its cores' own (their
// libretro_core_options.h, retroarch-s2's config.def.h); a value a core doesn't know is left aside by RetroArch, which then uses its default.
#include "ra_settings.h"

#include <sys/stat.h>

#include <cstdio>
#include <cstring>

namespace ra {

namespace {
const std::vector<Choice> kOnOff = {{"false", "Non"}, {"true", "Oui"}};
const std::vector<Choice> kOff = {{"disabled", "Non"}, {"enabled", "Oui"}};
const std::vector<Choice> kCombos = {
    {"0", "Aucun"},
    {"4", "Plus + Moins"},
    {"6", "L + R"},
    {"10", "ZL + ZR"},
    {"2", "Clic des deux sticks"},
    {"3", "L + R + Plus + Moins"},
    {"1", "Bas + Y + L + R"},
    {"9", "Bas + Moins"},
    {"7", "Maintenir Plus"},
    {"8", "Maintenir Moins"},
};
const std::vector<Choice> kFrameskip = {{"disabled", "Non"}, {"auto", "Automatique (si ça rame)"}, {"auto_threshold", "Automatique (seuil)"},
                                        {"fixed_interval", "Une image sur deux"}};
}  // namespace

const std::vector<Setting> &global() {
    static const std::vector<Setting> s = {
        {"input_menu_toggle_gamepad_combo", "Ouvrir le menu RetroArch en jeu",
         "Les boutons à presser ensemble pendant une partie pour ouvrir le menu (sauvegarder, charger, options…).", "4", kCombos},
        {"input_quit_gamepad_combo", "Quitter le jeu",
         "Les boutons qui ferment le jeu d'un coup, sans passer par le menu. Pense à sauvegarder avant.", "0", kCombos},
        {"savestate_auto_save", "Sauvegarder l'état en quittant",
         "En quittant un jeu, RetroArch garde l'instant exact où tu en étais (en plus des sauvegardes du jeu).", "false", kOnOff},
        {"savestate_auto_load", "Reprendre là où j'en étais",
         "Au lancement, le jeu repart de l'état gardé en quittant. Va avec le réglage du dessus.", "false", kOnOff},
        {"aspect_ratio_index", "Format de l'image",
         "« Celui de la console » garde les proportions d'origine. « Plein écran » étire l'image sur tout l'écran.", "22",
         {{"22", "Celui de la console (conseillé)"}, {"0", "4:3"}, {"1", "16:9"}, {"21", "Pixels carrés"}, {"24", "Plein écran (étiré)"}}},
        {"video_scale_integer", "Agrandissement entier",
         "Agrandit l'image d'un nombre entier de fois : des pixels tous de la même taille, avec des bandes noires autour.", "false", kOnOff},
        {"video_smooth", "Lisser l'image",
         "Adoucit les pixels. Non : une image nette, comme sur la console d'origine.", "false", kOnOff},
        {"video_shader_enable", "Effets d'image (shaders)",
         "Active les effets choisis dans RetroArch (écran cathodique, LCD…). Non : un peu plus rapide.", "true", kOnOff},
        {"fps_show", "Afficher les images par seconde",
         "Un compteur dans un coin : pratique pour voir si un jeu rame (60 = pleine vitesse pour la plupart des consoles).", "false",
         kOnOff},
        {"rewind_enable", "Retour en arrière",
         "Permet de revenir quelques secondes en arrière en jeu. Demande plus de calcul : à éviter sur les consoles lourdes.", "false",
         kOnOff},
        {"menu_swap_ok_cancel_buttons", "Boutons du menu RetroArch",
         "Quel bouton valide dans les menus de RetroArch.", "true", {{"true", "A valide, B revient (Nintendo)"}, {"false", "B valide, A revient"}}},
    };
    return s;
}

const CoreSpec *core_spec(const std::string &core) {
    static const std::vector<CoreSpec> specs = {
        {"melonds", "melonDS (Nintendo DS)", "melonDS",
         {
             {"melonds_threaded_renderer", "Rendu 3D sur un cœur à part",
              "La 3D est calculée en parallèle du reste : bien plus fluide sur Switch 2. Conseillé : Oui.", "disabled", kOff},
             {"melonds_jit_enable", "Recompilateur (JIT)",
              "Traduit le code de la DS à la volée : beaucoup plus rapide. À laisser sur Oui (compte au prochain lancement).", "enabled", kOff},
             {"melonds_screen_layout", "Disposition des écrans", "Où vont les deux écrans de la DS sur celui de la Switch.", "Top/Bottom",
              {{"Top/Bottom", "Haut / bas"},
               {"Left/Right", "Côte à côte"},
               {"Hybrid Top", "Grand écran du haut + petit"},
               {"Hybrid Bottom", "Grand écran du bas + petit"},
               {"Top Only", "Écran du haut seul"},
               {"Bottom Only", "Écran du bas seul"},
               {"Bottom/Top", "Bas / haut (inversé)"},
               {"Right/Left", "Côte à côte (inversé)"}}},
             {"melonds_screen_gap", "Écart entre les écrans", "Un espace noir entre les deux écrans, comme sur la vraie DS.", "0",
              {{"0", "Aucun"}, {"2", "Petit"}, {"4", "Moyen"}, {"8", "Grand"}}},
             {"melonds_touch_mode", "Écran tactile de la DS", "Comment toucher l'écran du bas.", "Mouse",
              {{"Touch", "Écran tactile de la Switch"}, {"Joystick", "Stick droit"}, {"Mouse", "Pointeur (souris)"}, {"disabled", "Désactivé"}}},
             {"melonds_swapscreen_mode", "Échange des écrans", "Le bouton d'échange des écrans : un appui bascule, ou il faut le maintenir.",
              "Toggle", {{"Toggle", "Un appui bascule"}, {"Hold", "Maintenir"}}},
             {"melonds_language", "Langue de la DS", "La langue que la console donne aux jeux qui en ont plusieurs.", "English",
              {{"French", "Français"}, {"English", "Anglais"}, {"German", "Allemand"}, {"Spanish", "Espagnol"}, {"Italian", "Italien"},
               {"Japanese", "Japonais"}}},
             {"melonds_boot_directly", "Démarrer le jeu directement", "Sans passer par le menu de la DS.", "enabled", kOff},
             {"melonds_console_mode", "Console", "DS, ou DSi pour les jeux qui en profitent (plus lourd, demande les fichiers de la DSi).", "DS",
              {{"DS", "DS"}, {"DSi", "DSi"}}},
         }},
        {"mgba", "mGBA (Game Boy Advance)", "mGBA",
         {
             {"mgba_skip_bios", "Passer l'intro du BIOS", "Le logo du démarrage est sauté (si tu as mis le BIOS).", "OFF", {{"OFF", "Non"}, {"ON", "Oui"}}},
             {"mgba_color_correction", "Couleurs de l'écran d'origine", "Rend les couleurs plus douces, comme sur l'écran de la console.", "OFF",
              {{"OFF", "Non"}, {"Auto", "Automatique"}, {"GBA", "Game Boy Advance"}, {"GBC", "Game Boy Color"}}},
             {"mgba_interframe_blending", "Effet d'écran LCD", "Mélange les images comme l'écran d'origine : certains effets de transparence en ont besoin.",
              "OFF", {{"OFF", "Non"}, {"mix", "Mélange simple"}, {"mix_smart", "Mélange intelligent"}, {"lcd_ghosting", "Rémanence LCD"}}},
             {"mgba_frameskip", "Sauter des images", "Si un jeu rame, n'en affiche pas toutes les images pour garder la vitesse.", "disabled", kFrameskip},
             {"mgba_sgb_borders", "Bordures Super Game Boy", "Les cadres des jeux Game Boy prévus pour le Super Game Boy.", "ON", {{"ON", "Oui"}, {"OFF", "Non"}}},
         }},
        {"gambatte", "Gambatte (Game Boy)", "Gambatte",
         {
             {"gambatte_gb_colorization", "Couleurs des jeux Game Boy", "Donne des couleurs aux jeux en noir et blanc.", "disabled",
              {{"disabled", "Non (vert et noir)"}, {"auto", "Automatique"}, {"GBC", "Comme la Game Boy Color"}, {"SGB", "Comme le Super Game Boy"},
               {"internal", "Palette choisie dessous"}}},
             {"gambatte_gb_internal_palette", "Palette", "Utilisée quand « Couleurs » est sur « Palette choisie ».", "GB - DMG",
              {{"GB - DMG", "Game Boy (vert)"}, {"GB - Pocket", "Game Boy Pocket"}, {"GB - Light", "Game Boy Light"}, {"GBC - Brown", "Marron"},
               {"GBC - Blue", "Bleu"}, {"GBC - Grayscale", "Gris"}}},
             {"gambatte_gbc_color_correction", "Couleurs de l'écran d'origine", "Rend les couleurs Game Boy Color plus douces, comme sur la console.",
              "GBC only", {{"GBC only", "Jeux Game Boy Color"}, {"always", "Toujours"}, {"disabled", "Non"}}},
             {"gambatte_mix_frames", "Effet d'écran LCD", "Mélange les images comme l'écran d'origine (certains clignotements deviennent des transparences).",
              "disabled", {{"disabled", "Non"}, {"mix", "Mélange"}, {"lcd_ghosting", "Rémanence LCD"}}},
         }},
        {"snes9x", "Snes9x (Super Nintendo)", "Snes9x",
         {
             {"snes9x_aspect", "Proportions", "4:3 : comme sur une télé. Sans correction : les pixels de la console tels quels.", "4:3",
              {{"4:3", "4:3 (télé)"}, {"uncorrected", "Sans correction"}, {"auto", "Automatique"}}},
             {"snes9x_overscan", "Couper les bords", "Retire les bandes que les télés cachaient.", "enabled",
              {{"enabled", "Oui"}, {"auto", "Automatique"}, {"disabled", "Non"}}},
             {"snes9x_reduce_sprite_flicker", "Moins de clignotements", "Affiche plus de sprites à la fois (peut gêner certains jeux).", "disabled", kOff},
             {"snes9x_hires_blend", "Lissage haute résolution", "Adoucit les jeux qui alternent deux résolutions (transparences).", "disabled",
              {{"disabled", "Non"}, {"merge", "Fusion"}, {"blur", "Flou"}}},
         }},
        {"snes9x2010", "Snes9x 2010 (Super Nintendo)", "Snes9x 2010",
         {
             {"snes9x_2010_aspect", "Proportions", "4:3 : comme sur une télé. Sans correction : les pixels de la console tels quels.", "auto",
              {{"auto", "Automatique"}, {"4:3", "4:3 (télé)"}, {"uncorrected", "Sans correction"}}},
             {"snes9x_2010_frameskip", "Sauter des images", "Si un jeu rame, n'en affiche pas toutes les images pour garder la vitesse.", "disabled",
              {{"disabled", "Non"}, {"auto", "Automatique"}}},
             {"snes9x_2010_reduce_sprite_flicker", "Moins de clignotements", "Affiche plus de sprites à la fois (peut gêner certains jeux).", "disabled", kOff},
         }},
        {"mesen", "Mesen (NES)", "Mesen",
         {
             {"mesen_aspect_ratio", "Proportions", "Automatique : comme sur une télé de l'époque.", "Auto",
              {{"Auto", "Automatique"}, {"No Stretching", "Pixels carrés"}, {"4:3", "4:3"}, {"16:9", "16:9 (étiré)"}}},
             {"mesen_nospritelimit", "Moins de clignotements", "Lève la limite de sprites par ligne de la NES (peut gêner quelques effets).", "disabled", kOff},
             {"mesen_ntsc_filter", "Effet télé (NTSC)", "Imite l'image d'une télé branchée en câble d'époque.", "Disabled",
              {{"Disabled", "Non"}, {"Composite (Blargg)", "Câble composite"}, {"S-Video (Blargg)", "S-Vidéo"}, {"RGB (Blargg)", "RVB"}}},
             {"mesen_palette", "Couleurs", "La palette de couleurs de la NES.", "Default",
              {{"Default", "Par défaut"}, {"Nes Classic", "NES Classic Mini"}, {"Composite Direct (by FirebrandX)", "Composite (FirebrandX)"},
               {"Original Hardware (by FirebrandX)", "Console d'origine (FirebrandX)"}, {"Sony CXA2025AS", "Télé Sony"}}},
         }},
        {"fceumm", "FCEUmm (NES)", "FCEUmm",
         {
             {"fceumm_aspect", "Proportions", "8:7 : les pixels de la console. 4:3 : comme sur une télé.", "8:7 PAR", {{"8:7 PAR", "8:7"}, {"4:3", "4:3 (télé)"}, {"PP", "Pixels carrés"}}},
             {"fceumm_overscan", "Couper les bords", "Retire les 8 pixels de chaque bord que les télés cachaient.", "enabled", {{"enabled", "Oui"}, {"disabled", "Non"}}},
             {"fceumm_nospritelimit", "Moins de clignotements", "Lève la limite de sprites par ligne de la NES (peut gêner quelques effets).", "disabled", kOff},
             {"fceumm_ntsc_filter", "Effet télé (NTSC)", "Imite l'image d'une télé branchée en câble d'époque.", "disabled",
              {{"disabled", "Non"}, {"composite", "Câble composite"}, {"svideo", "S-Vidéo"}, {"rgb", "RVB"}}},
             {"fceumm_palette", "Couleurs", "La palette de couleurs de la NES.", "default",
              {{"default", "Par défaut"}, {"nes-classic-fbx-fs", "NES Classic Mini"}, {"wii-vc", "Console virtuelle Wii"}, {"composite-direct-fbx", "Composite (FirebrandX)"}}},
         }},
        {"genesis_plus_gx", "Genesis Plus GX (Mega Drive, Master System, Game Gear)", "Genesis Plus GX",
         {
             {"genesis_plus_gx_aspect_ratio", "Proportions", "Automatique : comme sur une télé de l'époque.", "auto",
              {{"auto", "Automatique"}, {"4:3", "4:3"}, {"Uncorrected", "Sans correction"}}},
             {"genesis_plus_gx_no_sprite_limit", "Moins de clignotements", "Lève la limite de sprites par ligne (peut gêner quelques effets).", "disabled", kOff},
             {"genesis_plus_gx_blargg_ntsc_filter", "Effet télé (NTSC)", "Imite l'image d'une télé branchée en câble d'époque.", "disabled",
              {{"disabled", "Non"}, {"composite", "Câble composite"}, {"svideo", "S-Vidéo"}, {"rgb", "RVB"}}},
             {"genesis_plus_gx_lcd_filter", "Effet d'écran LCD (Game Gear)", "Mélange les images comme l'écran de la Game Gear.", "disabled", kOff},
             {"genesis_plus_gx_region_detect", "Région", "Automatique : celle du jeu. Une autre pour jouer à la vitesse d'une autre région.", "auto",
              {{"auto", "Automatique"}, {"pal", "Europe (50 Hz)"}, {"ntsc-u", "États-Unis (60 Hz)"}, {"ntsc-j", "Japon (60 Hz)"}}},
         }},
        {"picodrive", "PicoDrive (Mega Drive, 32X)", "PicoDrive",
         {
             {"picodrive_aspect", "Proportions", "PAR : les pixels de la console. 4:3 : comme sur une télé.", "PAR", {{"PAR", "Pixels de la console"}, {"4/3", "4:3"}, {"CRT", "Télé cathodique"}}},
             {"picodrive_sprlim", "Moins de clignotements", "Lève la limite de sprites par ligne (peut gêner quelques effets).", "disabled", kOff},
             {"picodrive_renderer", "Rendu", "Précis : le plus fidèle. Rapide : pour un jeu qui rame.", "accurate",
              {{"accurate", "Précis"}, {"good", "Bon"}, {"fast", "Rapide"}}},
         }},
        {"mupen64plus_next", "Mupen64Plus-Next (Nintendo 64)", "Mupen64Plus-Next",
         {
             {"mupen64plus-rdp-plugin", "Moteur graphique", "ParaLLEl : le plus fidèle, par la carte graphique (Vulkan). GLideN64 demande le pilote vidéo « gl ».",
              "parallel", {{"parallel", "ParaLLEl-RDP (conseillé)"}, {"gliden64", "GLideN64"}}},
             {"mupen64plus-parallel-rdp-upscaling", "Résolution (ParaLLEl)", "Plus fine, mais plus lourde. 1x : celle de la N64.", "1x",
              {{"1x", "1x (N64)"}, {"2x", "2x"}, {"4x", "4x"}}},
             {"mupen64plus-aspect", "Format", "16:9 élargit le champ de vision dans les jeux qui le permettent (sinon image étirée).", "4:3",
              {{"4:3", "4:3"}, {"16:9 adjusted", "16:9"}}},
             {"mupen64plus-pak1", "Accessoire de la manette 1", "Ce qui est branché dans la manette : Memory Pak, Rumble Pak (vibrations)…", "memory",
              {{"memory", "Memory Pak"}, {"rumble", "Rumble Pak"}, {"transfer", "Transfer Pak"}, {"none", "Rien"}}},
             {"mupen64plus-parallel-rdp-vi-bilinear", "Lisser l'image (ParaLLEl)", "Le filtre de la N64. Non : des pixels nets.", "True",
              {{"True", "Oui"}, {"False", "Non"}}},
         }},
        {"pcsx_rearmed", "PCSX ReARMed (PlayStation)", "PCSX-ReARMed",
         {
             {"pcsx_rearmed_neon_enhancement_enable", "Résolution doublée", "Une 3D plus fine. Plus lourd : à couper si un jeu rame.", "disabled", kOff},
             {"pcsx_rearmed_dithering", "Tramage", "Le motif de points de la PlayStation dans les dégradés. Non : des couleurs plus lisses.", "enabled",
              {{"enabled", "Oui"}, {"disabled", "Non"}}},
             {"pcsx_rearmed_frameskip_type", "Sauter des images", "Si un jeu rame, n'en affiche pas toutes les images pour garder la vitesse.", "disabled", kFrameskip},
             {"pcsx_rearmed_show_bios_bootlogo", "Logo PlayStation au démarrage", "Montre l'intro de la console (avec le vrai BIOS).", "disabled", kOff},
             {"pcsx_rearmed_vibration", "Vibrations", "Les vibrations des manettes DualShock.", "enabled", {{"enabled", "Oui"}, {"disabled", "Non"}}},
         }},
        {"flycast", "Flycast (Dreamcast)", "Flycast",
         {
             {"reicast_internal_resolution", "Résolution", "Plus fine, mais plus lourde. 1x : celle de la Dreamcast.", "1x", {{"1x", "1x (Dreamcast)"}, {"2x", "2x"}}},
             {"reicast_widescreen_hack", "Écran large (astuce)", "Affiche en 16:9 en élargissant le champ (des objets peuvent apparaître au bord).", "disabled", kOff},
             {"reicast_frame_skipping", "Sauter des images", "Si un jeu rame, n'en affiche pas toutes les images.", "disabled", {{"disabled", "Non"}, {"1", "Une sur deux"}}},
             {"reicast_language", "Langue de la console", "Pour les jeux en plusieurs langues.", "Default",
              {{"Default", "Par défaut"}, {"French", "Français"}, {"English", "Anglais"}, {"Japanese", "Japonais"}}},
         }},
        {"mednafen_pce_fast", "Beetle PCE Fast (PC Engine)", "Beetle PCE Fast",
         {
             {"pce_fast_nospritelimit", "Moins de clignotements", "Lève la limite de sprites par ligne (peut gêner quelques effets).", "disabled", kOff},
         }},
    };
    for (const CoreSpec &c : specs)
        if (core == c.core) return &c;
    return nullptr;
}

std::string core_of(const std::string &nro) {
    const size_t slash = nro.find_last_of('/');
    std::string f = nro.substr(slash == std::string::npos ? 0 : slash + 1);
    const char *tail = "_libretro_libnx.nro";
    if (f.size() <= strlen(tail) || f.compare(f.size() - strlen(tail), std::string::npos, tail)) return "";
    return f.substr(0, f.size() - strlen(tail));
}

namespace {
std::vector<std::string> read_lines(const std::string &file) {
    std::vector<std::string> out;
    if (FILE *f = fopen(file.c_str(), "rb")) {
        std::string cur;
        char buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0)
            for (size_t i = 0; i < n; i++) {
                if (buf[i] == '\n') {
                    if (!cur.empty() && cur.back() == '\r') cur.pop_back();
                    out.push_back(cur);
                    cur.clear();
                } else {
                    cur += buf[i];
                }
            }
        if (!cur.empty()) out.push_back(cur);
        fclose(f);
    }
    return out;
}

// the key of a "key = value" line ("" for another line)
std::string key_of(const std::string &line) {
    size_t i = 0;
    while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) i++;
    const size_t eq = line.find('=', i);
    if (eq == std::string::npos || line[i] == '#') return "";
    size_t e = eq;
    while (e > i && (line[e - 1] == ' ' || line[e - 1] == '\t')) e--;
    return line.substr(i, e - i);
}

std::string value_of(const std::string &line) {
    std::string v = line.substr(line.find('=') + 1);
    size_t i = 0;
    while (i < v.size() && (v[i] == ' ' || v[i] == '\t')) i++;
    v = v.substr(i);
    while (!v.empty() && (v.back() == ' ' || v.back() == '\t')) v.pop_back();
    if (v.size() >= 2 && v.front() == '"' && v.back() == '"') v = v.substr(1, v.size() - 2);
    return v;
}

void make_parents(const std::string &file) {
    for (size_t i = 1; i < file.size(); i++)
        if (file[i] == '/' && file[i - 1] != ':') mkdir(file.substr(0, i).c_str(), 0777);
}
}  // namespace

std::string cfg_get(const std::string &file, const std::string &key) {
    std::string found;
    for (const std::string &l : read_lines(file))
        if (key_of(l) == key) found = value_of(l);
    return found;
}

bool cfg_set(const std::string &file, const std::string &key, const std::string &value) {
    std::vector<std::string> lines = read_lines(file), out;
    bool done = false;
    for (const std::string &l : lines) {
        if (key_of(l) != key) {
            out.push_back(l);
        } else if (!done && !value.empty()) {
            out.push_back(key + " = \"" + value + "\"");
            done = true;
        }
    }
    if (!done && !value.empty()) out.push_back(key + " = \"" + value + "\"");
    make_parents(file);
    const std::string part = file + ".part";
    FILE *f = fopen(part.c_str(), "wb");
    if (!f) return false;
    for (const std::string &l : out) fprintf(f, "%s\n", l.c_str());
    const bool ok = fclose(f) == 0;
    if (!ok) return false;
    remove(file.c_str());  // (the card's file system won't rename over a file)
    return rename(part.c_str(), file.c_str()) == 0;
}

int choice_index(const Setting &s, const std::string &value) {
    for (size_t i = 0; i < s.choices.size(); i++)
        if (value == s.choices[i].value) return (int)i;
    return -1;
}

}  // namespace ra
