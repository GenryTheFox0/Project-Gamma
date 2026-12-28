// Only inspect the actor owned by the current animation callback. A retired
// soldier's address can be reused for a living one in less than 250 ms.
namespace gamma_pose {
inline uint32_t soldierRig(const uint8_t* base, uint32_t actor, uint8_t on) {
    if (ppc_ld32(base + actor) != 0x820384e8u ||
        ppc_ld32(base + actor + 1216) != 0 || !ppc_ld32(base + actor + 340))
        return 0;
    const uint32_t component = ppc_ld32(base + actor + 396);
    if (!component || !(ppc_ld32(base + component + 44) & 1u) ||
        base[component + 52] != on) return 0;
    const uint32_t rig = ppc_ld32(base + component + 4);
    if (!rig || !base[rig]) return 0; // 82621B48 and 8262242C
    const uint32_t manager = ppc_ld32(base + rig + 32);
    return manager && base[manager + 85] ? rig : 0;
}

// FullyEngageRagdoll_z would remove the outgoing clip before starting
// physics. Use the existing direct transition when Start was missed.
inline bool missingStart(const uint8_t* base, uint32_t actor, uint32_t flags) {
    return (flags & 0xf8u) == 0x80u && soldierRig(base, actor, 0);
}

// The carry code has already set 0x10. Retire a half-engaged driver in
// exactly the same order as a full one, before 825F4288 clears both trees.
inline bool partialPickup(const uint8_t* base, uint32_t actor, uint32_t flags) {
    return (flags & 0xf8u) == 0xb0u && soldierRig(base, actor, 1);
}

// A stale Started bit must not prevent a direct transition on an empty
// rig. Never register a second driver, interrupt a blend, or restart a
// component while the soldier is carried (0x10) or getting up (0x08).
inline bool emptyStartedRig(const uint8_t* base, uint32_t actor) {
    if ((base[actor + 976] & 0xb8u) != 0xa0u) return false;
    const uint32_t rig = soldierRig(base, actor, 0);
    return rig && !ppc_ld32(base + rig + 60) && !ppc_ld32(base + rig + 64);
}
} // namespace gamma_pose
