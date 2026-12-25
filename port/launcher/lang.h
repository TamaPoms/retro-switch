// The menu's languages: French, the one it's written in, and English (lang_en.inc, made by tools/launcher/make_lang.py from
// lang_en.json: {French: English}). L("…") is a text in the language chosen: itself in French, or when there's no English for it.
#pragma once

#include <string>

namespace lang {
void set(const std::string &code);  // "fr" or "en"
const std::string &code();
const char *tr(const char *fr);
}  // namespace lang

inline const char *L(const char *fr) { return lang::tr(fr); }
