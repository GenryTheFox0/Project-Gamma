// The mapped title with its award catalogue, as the hardware tests need it.
#pragma once
#include "test_exports.hpp"

constexpr uint32_t titleId = 0x534507F1, catalogueAddress = 0x8340E180, catalogueSize = 547622;
inline void mapTitle(uint32_t arguments) {
    startMemory();
    uint32_t size = 0x10000;
    assert(!mem::AllocateVirtual(arguments, size, mem::kMemReserve | mem::kMemCommit, PAGE_READWRITE));
    auto& title = gamma_data::active;
    title.title_id = titleId;
    title.base = 0x82000000;
    title.length = 0x14A0000;
    title.resources.push_back({"534507F1", catalogueAddress, catalogueSize});
    mem::ReserveImage(title.base, title.length);
}
