// The same material can be reloaded into several Variant objects. A stable
// shader identity + the exact Vulkan state survives streaming and new runs.
struct MaterialState {
    HlslKey vs{},ps{};
    uint32_t tail[14]{};
    bool operator==(const MaterialState& o) const {
        return !std::memcmp(this,&o,sizeof(*this));
    }
    static MaterialState make(const PipelineKey& k){
        MaterialState out{};
        out.vs=k.vs->boot_key;
        if(k.ps)out.ps=k.ps->boot_key;
        std::memcpy(out.tail,reinterpret_cast<const uint8_t*>(&k)+16,sizeof(out.tail));
        return out;
    }
};
static_assert(offsetof(PipelineKey,blend)==16 && sizeof(PipelineKey)==72 && sizeof(MaterialState)==88);
struct MaterialHash {
    size_t operator()(const MaterialState& key)const noexcept {return Hash64(&key,sizeof(key));}
};
static constexpr MaterialState commonMaterials[]={
#include "vulkan_states.inc"
};
