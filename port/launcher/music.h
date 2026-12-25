// The menu's background music: the PC app's tracks on the card, sdmc:/retro-switch/music/<console>/ (that console's, while its tab is
// shown) and sdmc:/retro-switch/music/all/ (every other tab's, and a console's with none of its own), .mp3, .ogg or .wav, one after the
// other. Decoded here (minimp3, stb_vorbis: both public domain), brought to 48 kHz, fed to the console's sound (nx_host's audio_push)
// from the menu's loop, a little at a time. Réglages: on or off, its volume (launcher/music.txt, music_volume.txt).
#pragma once
#include <string>

namespace music {
void init(const std::string &root, bool on, int volume_percent);
void show(const std::string &console_id);  // the tab shown: its music, or all's (a track already playing from the same folder goes on)
void tick();                               // each frame: the next bit decoded and queued, a fade carried on
void stop();                               // before a game starts: silence at once
void set_on(bool on);
void set_volume(int percent);
std::string playing();                     // the track playing ("" none)
}  // namespace music
