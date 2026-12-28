#pragma once
#include <filesystem>
namespace gamma_profiles {
inline constexpr int count=6;
inline int active=1; // fixed before the first game thread is started
std::filesystem::path saves(int slot);
bool Begin() noexcept;
void Backup() noexcept;
int Status(int slot) noexcept; // -1 inaccessible, 0 empty, 1 valid
int Recover(int from) noexcept; // positive destination slot or 0
bool CanRecover(int from) noexcept;
}