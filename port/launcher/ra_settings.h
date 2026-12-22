// RetroArch's settings as the launcher's « Réglages » screen offers them: a few chosen ones, in French, with what each does. Those for every
// console go to RetroArch's own file (sdmc:/retroarch/retroarch.cfg); a core's, to the file RetroArch keeps its options in
// (sdmc:/retroarch/config/<the core's name>/<the core's name>.opt). Both are "key = "value"" lines: one changed in place, the others
// kept as they are, so what was set in RetroArch's menu stays. RetroArch reads them when it starts, at the next game.
#pragma once
#include <string>
#include <vector>

namespace ra {

struct Choice {
    const char *value, *label;
};

struct Setting {
    const char *key, *label, *help;
    const char *def;  // what RetroArch or the core uses when the file doesn't say
    std::vector<Choice> choices;
};

struct CoreSpec {
    const char *core;     // its file's name: <core>_libretro_libnx.nro
    const char *name;     // as people know it
    const char *library;  // its name for RetroArch: the options' folder and file
    std::vector<Setting> settings;
};

// the settings for every console
const std::vector<Setting> &global();
// a core's, nullptr for a core with none prepared
const CoreSpec *core_spec(const std::string &core);
// "melonds" from ".../melonds_libretro_libnx.nro" ("" for another kind of file)
std::string core_of(const std::string &nro);

// a "key = "value"" file: the value ("" if the key isn't there); set it ("": the line taken out, back to the default)
std::string cfg_get(const std::string &file, const std::string &key);
bool cfg_set(const std::string &file, const std::string &key, const std::string &value);

// the choice shown for a value: its index in s.choices, -1 if it isn't one of them
int choice_index(const Setting &s, const std::string &value);

}  // namespace ra
