// A presentation owns immutable data, never a pointer into a game's
// mutable fetch table. Direct D3D12 presentation uses only these host
// fields. Keep the decoded texture for captures and non-resolved frames.
namespace gpu {
struct DesktopFrameView {
    uint64_t sequence=0;
    uint64_t resolvedKey=0;
    uint32_t mapping=0;
    uint32_t width=0,height=0;
    xenos::TextureFetch source{};
};
DesktopFrameView DecodeDesktopFrame(const uint32_t* words);
bool HasDesktopPresenter(Backend& backend);
void DispatchDesktopFrame(Backend& backend,const DesktopFrameView& frame);
}
