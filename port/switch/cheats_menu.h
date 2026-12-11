// The in-game menu's "Cheat codes" view (frontend_switch.cpp draws it like its other views): the game's codes (cheats.h) and a search
// of its memory, as 3Dii U's menu had them.
//
// Codes: the search's row, the row that adds a code, then a row a code (A or Left/Right: on or off, X: its name and lines changed, Y
// twice: taken away). Search: the value's type, the two ways to start, the steps that narrow it, then what's left (A: a new value, and a
// code that keeps it if it's named). A step that asks for text (the console's keyboard) or reads the memory runs on a thread of its own:
// the view waits meanwhile.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace cheats_menu {

struct Row {
    std::string label, value;
};

void open();  // the codes read again, the codes' page shown
// what the view shows now: its rows, its title, the line under them; sel is the row chosen
void content(std::vector<Row> &rows, std::string &title, std::string &help, int &sel);
// a press while the view is shown (Switch buttons, HidNpadButton_*): false when B leaves it
bool input(uint64_t down);
bool busy();  // a step running (the keyboard, a search): the view redrawn when it ends
// what the main view's row says: "3 of 5 on", "none"
std::string summary();

}  // namespace cheats_menu
