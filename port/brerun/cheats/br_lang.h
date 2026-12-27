// SPDX-License-Identifier: GPL-2.0-only
// The in-game menu in French when the console is (Retro Switch): each caption the overlay prints (direct_hud_draw.inc's br_print)
// is looked up here whole, and its French said instead. Captions made with numbers in them are written in French where they are
// made (br_cheats.cpp's T). No C library: the overlay draws on the game's threads.
#pragma once
#include <stdint.h>

extern int br_lang_fr;  // (br_cheats.cpp; set before the game starts, br_cheat_nx.c)

static const char *const br_fr_table[][2] = {
    // NX2 BreRun's menu
    {"Resume game", "Reprendre le jeu"},
    {"Return to the game.", "Revenir au jeu."},
    {"Return to the main menu.", "Revenir au menu principal."},
    {"Graphics", "Graphismes"},
    {"Adjust FPS and console mode.", "Images par seconde et mode de la console."},
    {"Frame limit", "Limite d'images"},
    {"Cap FPS without forcing extra frames.", "Limite les images sans en forcer d'autres."},
    {"A frame limit can reduce FPS.", "Une limite d'images peut les réduire."},
    {"Console mode", "Mode de la console"},
    {"Some games read this only at startup.", "Certains jeux ne le lisent qu'au démarrage."},
    {"Docked", "Sur la station"},
    {"Handheld", "Portable"},
    {"System", "Système"},
    {"Off", "Non"},
    {"On", "Oui"},
    {"Unavailable", "Indisponible"},
    {"The game manages its own buffers.", "Le jeu gère ses propres images."},
    {"Performance HUD", "Affichage des performances"},
    {"Show or hide metrics for this session.", "Montre ou cache les mesures pour cette partie."},
    {"Overlay settings", "Réglages de l'affichage"},
    {"Change the view, position and layout.", "La vue, la position et la disposition."},
    {"Change the panel during play.", "Change le panneau pendant le jeu."},
    {"Display mode", "Vue"},
    {"Full", "Complète"},
    {"Compact", "Compacte"},
    {"Graphs", "Graphiques"},
    {"Compact data", "Données compactes"},
    {"Choose the Compact view readout.", "Ce que montre la vue compacte."},
    {"Process", "Processus"},
    {"Position", "Position"},
    {"Move the panel to another corner.", "Met le panneau dans un autre coin."},
    {"Top left", "En haut à gauche"},
    {"Top right", "En haut à droite"},
    {"Bottom left", "En bas à gauche"},
    {"Bottom right", "En bas à droite"},
    {"Opacity", "Opacité"},
    {"Adjust the panel background only.", "Le fond du panneau seulement."},
    {"Solid", "Opaque"},
    {"Solid only", "Opaque seulement"},
    {"Menu layout", "Disposition du menu"},
    {"Change the settings layout.", "Change la disposition des réglages."},
    {"Full screen", "Plein écran"},
    {"Sidebar", "Barre latérale"},
    {"In-game menu", "Menu en jeu"},
    {"Experimental settings", "Réglages expérimentaux"},
    {"Changes apply at the next launch.", "Pris en compte au prochain lancement."},
    {"IPS patches", "Patchs IPS"},
    {"Check conflicts and the SD card.", "Vérifie les conflits et la carte SD."},
    {"Next page", "Page suivante"},
    {"Back", "Retour"},
    {"Not saved", "Pas enregistré"},
    {"Saving...", "Enregistrement..."},
    {"Select", "Choisir"},
    {"Defaults", "Par défaut"},
    {"Rendering paused", "Rendu en pause"},
    {"Game running", "Jeu en cours"},
    {"LIVE PERFORMANCE", "PERFORMANCES EN DIRECT"},
    {"PERFORMANCE AT OPEN", "PERFORMANCES À L'OUVERTURE"},
    {"Game buffer", "Image du jeu"},
    {"System display", "Écran du système"},
    {"Process RAM", "Mémoire du processus"},
    {"Graphics pool", "Mémoire graphique"},
    {"FPS history", "Historique des images"},
    {"30 seconds", "30 secondes"},
    {"Frame history   /   30 seconds", "Historique   /   30 secondes"},
    {"Time", "Temps"},
    // the cheats (br_cheats_menu.inc)
    {"Cheats", "Triches"},
    {"Codes, and a search of the game's memory.", "Des codes, et une recherche dans la mémoire du jeu."},
    {"Master", "Principal"},
    {"Search memory", "Chercher en mémoire"},
    {"A: on or off. Y: name, value, delete.", "A : activer ou couper. Y : nom, valeur, supprimer."},
    {"Edit", "Modifier"},
    {"Erase", "Effacer"},
    {"Code", "Code"},
    {"Value", "Valeur"},
    {"Delete", "Supprimer"},
    {"Delete: A again to confirm", "Supprimer : A encore pour confirmer"},
    {"Up/Down: letter. Left/Right: move. Y: erase. A: done.", "Haut/Bas : lettre. Gauche/Droite : se déplacer. Y : effacer. A : fini."},
    {"Up/Down: digit. Left/Right: move. A: done.", "Haut/Bas : chiffre. Gauche/Droite : se déplacer. A : fini."},
    {"A: rename the code.", "A : renommer le code."},
    {"A: change the value it keeps.", "A : changer la valeur qu'il garde."},
    {"This code doesn't keep a single value.", "Ce code ne garde pas une seule valeur."},
    {"Taken out of the game's codes file.", "Retiré du fichier de codes du jeu."},
    {"Type", "Type"},
    {"Value (Up/Down, Left/Right, A)", "Valeur (Haut/Bas, Gauche/Droite, A)"},
    {"New search: equal to the value", "Nouvelle recherche : égal à la valeur"},
    {"Keep", "Garder"},
    {"Results", "Résultats"},
    {"Searching...", "Recherche..."},
    {"Search the number the game shows, play, then keep what changed.", "Cherche le nombre affiché, joue, puis garde ce qui a changé."},
    {"A: make a code that keeps this value.", "A : faire un code qui garde cette valeur."},
    {"The value to keep it at, then A: a code is made and saved.", "La valeur à garder, puis A : le code est créé et enregistré."},
};

static inline const char *br_tr(const char *s) {
    if (!br_lang_fr || !s) return s;
    for (unsigned i = 0; i < sizeof br_fr_table / sizeof *br_fr_table; i++) {
        const char *a = br_fr_table[i][0], *b = s;
        while (*a && *a == *b) a++, b++;
        if (!*a && !*b) return br_fr_table[i][1];
    }
    return s;
}
