// SPDX-License-Identifier: GPL-2.0-only
// What Atmosphère's cheat VM takes from libstratosphere (its types and two macros), for its copy in NX2 BreRun (br_cheat_vm.cpp)
#pragma once
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>

namespace br::cheat {
    using u8 = std::uint8_t;
    using u16 = std::uint16_t;
    using u32 = std::uint32_t;
    using u64 = std::uint64_t;
    using s64 = std::int64_t;

    template <typename F> struct ScopeExit {
        F f;
        ~ScopeExit() { f(); }
    };
    struct ScopeExitMaker {
        template <typename F> ScopeExit<F> operator+(F f) { return ScopeExit<F>{f}; }
    };

    // (dmnt_cheat_types.hpp's, without the IPC parts)
    struct CheatProcessMetadata {
        struct MemoryRegionExtents {
            u64 base;
            u64 size;
        };
        u64 process_id;
        u64 program_id;
        MemoryRegionExtents main_nso_extents;
        MemoryRegionExtents heap_extents;
        MemoryRegionExtents alias_extents;
        MemoryRegionExtents aslr_extents;
        u8 main_nso_module_id[0x20];
    };
    struct CheatDefinition {
        char readable_name[0x40];
        uint32_t num_opcodes;
        uint32_t opcodes[0x100];
    };
    struct CheatEntry {
        bool enabled;
        uint32_t cheat_id;
        CheatDefinition definition;
    };
}

#define BR_CHEAT_CONCAT2(a, b) a##b
#define BR_CHEAT_CONCAT(a, b) BR_CHEAT_CONCAT2(a, b)
#define ON_SCOPE_EXIT auto BR_CHEAT_CONCAT(br_scope_exit_, __LINE__) = ::br::cheat::ScopeExitMaker{} + [&]()
#define R_DISCARD(expr) static_cast<void>(expr)
#define AMS_UNUSED(...) static_cast<void>(sizeof(__VA_ARGS__))
