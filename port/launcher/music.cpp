// The menu's background music (music.h).
#include "music.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <dirent.h>
#include <string>
#include <vector>

#include "nx_host.h"

#define MINIMP3_IMPLEMENTATION
#define MINIMP3_NO_SIMD
#include "../../third_party/minimp3/minimp3_ex.h"
#define STB_VORBIS_NO_PUSHDATA_API
#include "../../third_party/stb/stb_vorbis.c"
#undef L
#undef C
#undef R

namespace music {
namespace {
constexpr int kRate = 48000;           // (the console's: no resampling left to the sound thread)
constexpr int kQueue = kRate / 5;      // what's kept queued: a fifth of a second
constexpr int kChunk = 1024;
constexpr int kFadeFrames = 24;        // a change of folder: the music fades out over this many frames (0.4 s), then the next comes

std::string root_, dir_, want_dir_;
std::vector<std::string> tracks_;
size_t track_ = 0;
bool on_ = true;
int volume_ = 50;
int fade_ = -1;  // frames of fading out left (-1: none)

// one track being read: an MP3, an Ogg Vorbis or a WAV (PCM, 16 bits)
struct Decoder {
    int kind = 0;  // 0 none, 1 mp3, 2 ogg, 3 wav
    mp3dec_ex_t mp3{};
    stb_vorbis *ogg = nullptr;
    FILE *wav = nullptr;
    long wav_left = 0;
    int rate = 0, channels = 0;
    // (linear resampling to 48 kHz: the last two frames read, where we are between them)
    double pos = 1.0;
    int16_t prev[2]{}, cur[2]{};
    bool ended = false;
    std::vector<int16_t> in;  // frames read, not yet resampled
    size_t in_at = 0;

    void close() {
        if (kind == 1) mp3dec_ex_close(&mp3);
        if (kind == 2 && ogg) stb_vorbis_close(ogg);
        if (kind == 3 && wav) fclose(wav);
        kind = 0, ogg = nullptr, wav = nullptr, ended = false, pos = 1.0, in.clear(), in_at = 0;
    }

    bool open_wav(const std::string &path) {
        wav = fopen(path.c_str(), "rb");
        if (!wav) return false;
        unsigned char h[12];
        if (fread(h, 1, 12, wav) != 12 || memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4)) return false;
        int fmt = 0, bits = 0;
        for (;;) {
            unsigned char c[8];
            if (fread(c, 1, 8, wav) != 8) return false;
            const long size = (long)(c[4] | c[5] << 8 | c[6] << 16 | (unsigned)c[7] << 24);
            if (!memcmp(c, "fmt ", 4)) {
                unsigned char f[16];
                if (size < 16 || fread(f, 1, 16, wav) != 16) return false;
                fmt = f[0] | f[1] << 8, channels = f[2] | f[3] << 8, rate = (int)(f[4] | f[5] << 8 | f[6] << 16 | (unsigned)f[7] << 24);
                bits = f[14] | f[15] << 8;
                fseek(wav, size - 16 + (size & 1), SEEK_CUR);
            } else if (!memcmp(c, "data", 4)) {
                wav_left = size / 2;
                return fmt == 1 && bits == 16 && (channels == 1 || channels == 2) && rate > 0;
            } else {
                fseek(wav, size + (size & 1), SEEK_CUR);
            }
        }
    }

    bool open(const std::string &path) {
        close();
        std::string ext = path.substr(path.find_last_of('.') + 1);
        for (char &ch : ext) ch = (char)tolower((unsigned char)ch);
        if (ext == "mp3" && mp3dec_ex_open(&mp3, path.c_str(), MP3D_SEEK_TO_SAMPLE) == 0) {
            kind = 1, rate = mp3.info.hz, channels = mp3.info.channels;
        } else if (ext == "ogg") {
            int err = 0;
            ogg = stb_vorbis_open_filename(path.c_str(), &err, nullptr);
            if (!ogg) return false;
            const stb_vorbis_info i = stb_vorbis_get_info(ogg);
            kind = 2, rate = (int)i.sample_rate, channels = i.channels;
        } else if (ext == "wav") {
            kind = 3;
            if (!open_wav(path)) return close(), false;
        } else {
            return false;
        }
        if (rate <= 0 || channels <= 0) return close(), false;
        return true;
    }

    // up to n frames from the file, as stereo (0: its end)
    size_t read(int16_t *st, size_t n) {
        std::vector<int16_t> raw(n * std::max(channels, 1));
        size_t frames = 0;
        if (kind == 1) {
            frames = mp3dec_ex_read(&mp3, raw.data(), raw.size()) / channels;
        } else if (kind == 2) {
            // (its own channels down to two: stb_vorbis mixes them)
            frames = (size_t)stb_vorbis_get_samples_short_interleaved(ogg, 2, st, (int)(n * 2));
            return frames;
        } else if (kind == 3) {
            const long want = std::min((long)raw.size(), wav_left);
            frames = want > 0 ? fread(raw.data(), 2, (size_t)want, wav) / channels : 0;
            wav_left -= (long)(frames * channels);
        }
        for (size_t i = 0; i < frames; i++) {
            st[2 * i] = raw[i * channels];
            st[2 * i + 1] = raw[i * channels + (channels > 1 ? 1 : 0)];
        }
        return frames;
    }

    // n frames at 48 kHz into out; fewer at the track's end
    size_t pull(int16_t *out, size_t n) {
        const double step = (double)rate / kRate;
        size_t made = 0;
        while (made < n) {
            while (pos >= 1.0) {
                if (in_at >= in.size() / 2) {
                    if (ended) return made;
                    in.assign(kChunk * 2, 0);
                    const size_t got = read(in.data(), kChunk);
                    in.resize(got * 2), in_at = 0;
                    if (!got) {
                        ended = true;
                        return made;
                    }
                }
                prev[0] = cur[0], prev[1] = cur[1];
                cur[0] = in[2 * in_at], cur[1] = in[2 * in_at + 1];
                in_at++;
                pos -= 1.0;
            }
            for (int c = 0; c < 2; c++) out[2 * made + c] = (int16_t)(prev[c] + (cur[c] - prev[c]) * pos);
            made++;
            pos += step;
        }
        return made;
    }
} dec;

std::vector<std::string> tracks_in(const std::string &dir) {
    std::vector<std::string> out;
    if (DIR *d = opendir(dir.c_str())) {
        while (dirent *e = readdir(d)) {
            std::string n = e->d_name;
            if (n.empty() || n[0] == '.') continue;
            std::string low = n;
            for (char &c : low) c = (char)tolower((unsigned char)c);
            const size_t dot = low.find_last_of('.');
            if (dot == std::string::npos) continue;
            const std::string ext = low.substr(dot + 1);
            if (ext == "mp3" || ext == "ogg" || ext == "wav") out.push_back(dir + "/" + n);
        }
        closedir(d);
    }
    std::sort(out.begin(), out.end());
    return out;
}

void apply_volume() {
    const float fade = fade_ >= 0 ? (float)fade_ / kFadeFrames : 1.0f;
    nxhost::audio_volume(on_ ? volume_ / 100.0f * fade : 0.0f);
}

// the folder chosen now playing, from its first track (or its next, the folder the same)
void start(bool next) {
    dec.close();
    if (dir_ != want_dir_) tracks_ = tracks_in(want_dir_), track_ = 0, dir_ = want_dir_;
    else if (next && !tracks_.empty()) track_ = (track_ + 1) % tracks_.size();
    for (size_t tries = 0; tries < tracks_.size(); tries++) {
        if (dec.open(tracks_[track_])) {
            nxhost::audio_start();  // (the menu's sound output: started for the first track)
            printf("[music] %s\n", tracks_[track_].c_str());
            fflush(stdout);
            return;
        }
        track_ = (track_ + 1) % tracks_.size();  // (a track that won't open: the next)
    }
}
}  // namespace

void init(const std::string &root, bool on, int volume_percent) {
    root_ = root, on_ = on, volume_ = volume_percent;
    nxhost::audio_rate(kRate);
    apply_volume();
}

void show(const std::string &console_id) {
    const std::string own = root_ + "/retro-switch/music/" + console_id;
    const std::string want = !console_id.empty() && !tracks_in(own).empty() ? own : root_ + "/retro-switch/music/all";
    if (want == want_dir_) return;
    want_dir_ = want;
    if (dec.kind && dir_ != want_dir_) fade_ = kFadeFrames;  // (the music playing fades out first)
    else if (!dec.kind) start(false);
}

void tick() {
    if (fade_ >= 0) {
        apply_volume();
        if (fade_-- == 0) {
            fade_ = -1;
            start(false);
            apply_volume();
        }
    }
    if (!dec.kind || !on_) return;
    int16_t buf[kChunk * 2];
    for (int k = 0; k < 4; k++) {
        const int queued = nxhost::audio_queued();
        if (queued < 0 || queued + kChunk > kQueue) break;  // (never past the quarter second the output brings back)
        const size_t n = dec.pull(buf, kChunk);
        if (n) nxhost::audio_push(buf, n);
        if (n < kChunk) {  // (its end: the next track)
            start(true);
            if (!dec.kind) break;
        }
    }
}

void stop() {
    nxhost::audio_volume(0.0f);
    dec.close();
}

void set_on(bool on) {
    on_ = on;
    apply_volume();
}

void set_volume(int percent) {
    volume_ = percent;
    apply_volume();
}

std::string playing() { return dec.kind ? tracks_[track_] : ""; }
}  // namespace music
