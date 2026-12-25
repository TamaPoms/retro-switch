#include "lang.h"

#include <string_view>
#include <unordered_map>

namespace lang {
namespace {
const char *const kEnglish[][2] = {
#include "lang_en.inc"
};
std::string current = "fr";
const std::unordered_map<std::string_view, const char *> &english() {
    static const std::unordered_map<std::string_view, const char *> m = [] {
        std::unordered_map<std::string_view, const char *> t;
        for (const auto &p : kEnglish) t.emplace(p[0], p[1]);
        return t;
    }();
    return m;
}
}  // namespace

void set(const std::string &code) { current = code == "en" ? "en" : "fr"; }
const std::string &code() { return current; }

const char *tr(const char *fr) {
    if (!fr || current == "fr") return fr;
    const auto &t = english();
    const auto it = t.find(fr);
    return it == t.end() ? fr : it->second;
}
}  // namespace lang
