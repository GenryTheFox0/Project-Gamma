// The Python harness inserts the exact baseline or overlaid functions into
// each @@ marker, in two namespaces of the same executable.
// @@LIMITS@@
// @@RING@@
namespace geometry {
// @@KEPT@@
bool Unwritten(KeptVertices& k) {return k.watched;}
void WatchKept(KeptVertices& k, const uint8_t*, uint64_t) {k.watched=true;}
constexpr uint32_t kRootFetch=0, kConstBytes=4096;
struct D3D12Backend {
    struct Device {TestDevice* device; TestDevice* Get(){return device;}} dev_;
    struct Lane {
        std::vector<std::pair<gamma_formats::StreamKey,uint32_t>> stream_copies;
        std::vector<VertexFetchConstant> stream_consts;
        std::vector<KeptVertices> kept_vertices = std::vector<KeptVertices>(kKeptUploads);
        ID3D12Resource* vertex_chunk = nullptr;
        uint64_t chunk_size=kLaneChunk,upload_epoch=1,ring_generation=1;
        UploadChunks rings[kFrames];
        uint32_t views[kFrames]{};
        ComPtr<ID3D12CommandAllocator> allocs[kFrames];
    };
    std::array<std::unique_ptr<Lane>,1> lanes_{std::make_unique<Lane>()};
    Lane& lane=*lanes_[0];
    UploadChunks& ring=lane.rings[0];
    void RecycleLanes();
    using Ptr = D3D12_GPU_VIRTUAL_ADDRESS;
    uint64_t frame_=0;
    unsigned binds=0, mismatches=0;
    struct { Target* rt=nullptr; } bound;
    struct VS {ShaderInfo info;};
    Lane& L(){return lane;}
    UploadChunks& LaneRing(){return ring;}
    void Unbind() {}
    uint64_t RingRoom(uint64_t,uint64_t);
    Alloc Upload(uint64_t,uint64_t);
    // @@STREAM_DECLARATION@@
    Ptr HeldConstants(uint32_t,const void*,uint32_t) {return 1;}
    void BindViews(int,const ShaderInfo&,const ShaderInfo&) {
        lane.vertex_chunk=ring.list[ring.at].res.Get();
        ++binds;
    }
    void BindConstants(int,Ptr,int,Target*,int) {}
    void draw(const DrawArgs& a, const VS* vs) {
        int s=0,c=0,src_blend=0;
        ShaderInfo ps_info;
        uint32_t min=0, max=(9u<<20)/4-1;
        RingRoom(kDrawUploads,16);
        BindViews(s,vs->info,ps_info);
        // @@STREAM_CALL@@
        auto found=std::find_if(ring.list.begin(),ring.list.end(),[&](const auto& buf){
            return buf.res.Get()==lane.vertex_chunk;
        });
        CHECK(found!=ring.list.end());
        for(unsigned j=0;j<2;++j) {
            const auto offset=lane.stream_consts.at(j).address;
            if (offset+(9u<<20)>found->size || std::memcmp(found->map+offset,a.streams[j].data,9u<<20))++mismatches;
        }
    }
};
// @@RING_ROOM@@
// @@RECYCLE_LANES@@
// @@UPLOAD_STREAMS@@

void oversized(Warp& w) {
    constexpr uint32_t length=9u<<20;
    TestDevice dev{w.device.Get()};
    D3D12Backend backend{{&dev}};
    D3D12Backend::VS shader;
    shader.info.fetches.resize(2);
    std::vector<uint8_t> bytes(length*2u,0x55);
    std::fill(bytes.begin()+length,bytes.end(),0xa5);
    StreamFetch sf[2]{};
    for(unsigned i=0;i<2;++i) {
        sf[i].data=bytes.data()+i*length;
        sf[i].fetch.stride=4;
        sf[i].size=length;
    }
    DrawArgs args{};
    args.streams=sf;
    args.fenced=true;
    backend.Upload(kLaneChunk-kDrawUploads,16);
    backend.draw(args,&shader);
    CHECK(FIXED ? backend.mismatches==0 && backend.binds==2 : backend.mismatches==1 && backend.binds==1);
    std::printf("%s oversizedDrawMiB=18 streamMismatches=%u binds=%u\n",FIXED?"fixed":"prior",backend.mismatches,backend.binds);

    // Same frame, same resource address, same watched guest bytes. A
    // submit/recycle followed by unrelated writes invalidates old offsets.
    D3D12Backend recycled{{&dev}};
    shader.info.fetches.resize(1);
    shader.info.fetches[0].anywhere=true;
    sf[0].size=256u<<10;
    recycled.RingRoom(kDrawUploads,16);
    recycled.BindViews(0,shader.info,shader.info);
    recycled.UploadStreams(args,shader.info,0,1);
    CHECK(recycled.lane.stream_consts[0].address==0);
    recycled.RecycleLanes();
    auto other=recycled.Upload(sf[0].size,16);
    std::memset(other.cpu,0x33,sf[0].size);
    recycled.BindViews(0,shader.info,shader.info);
    recycled.UploadStreams(args,shader.info,0,1);
    const auto reused=recycled.lane.stream_consts[0].address;
    CHECK(FIXED ? reused==sf[0].size : reused==0);
    std::printf("%s sameFrameStaleOffset=%d\n",FIXED?"fixed":"prior",int(!reused));
}
}

namespace batch {
struct State { size_t id=0; };
struct DrawArgs { size_t id=0; };
using DrawSource = std::function<void(size_t, const State*&, const DrawArgs*&)>;
using DrawFinish = std::function<void(size_t)>;
struct Backend {
    virtual void Draw(const State&, const DrawArgs&) = 0;
    void DrawBatch(size_t count, const DrawSource& get, const DrawFinish& finish) {
        for (size_t i=0; i<count; ++i) {
            const State* s=nullptr;
            const DrawArgs* a=nullptr;
            get(i,s,a);
            if(finish)finish(i);
            Draw(*s,*a);
        }
    }
};
struct Sink {
    Sink* operator->() { return this; }
    ID3D12CommandList* Get() { return nullptr; }
    HRESULT Close() { return S_OK; }
    HRESULT Reset(ID3D12CommandList*, void*) { return S_OK; }
    void ExecuteCommandLists(UINT, ID3D12CommandList**) {}
};
struct Lane {
    Sink cl;
    uint32_t views[kFrames]{}, peak_views=0, view_base=0, view_count=kRenderLaneViews;
    uint32_t high=0;
    uint64_t overlaps=0, draws=0;
    struct {} binds;
    std::unordered_set<int> tables[2];
};
static thread_local Lane* active = nullptr;
struct Pool {
    int parallel=32;
    template<class F> void Run(size_t count,F callback) {
        if (parallel > 0) {
            --parallel;
            std::vector<std::thread> list;
            for (size_t i=0; i<count; ++i) list.emplace_back(callback,i);
            for (auto& worker:list) worker.join();
        } else {
            for (size_t i=0; i<count; ++i) callback(i);
        }
    }
};
struct D3D12Backend : Backend {
    std::array<std::unique_ptr<Lane>,kLanes> lanes_{};
    uint64_t frame_=0, owner_waits_=0, batch_waits_=0, serial_batches_=0, submits=0;
    uint32_t sampler_switches_=0, samplers_used_=0;
    bool forceSwitch=false;
    Sink queue_;
    struct { Sink alloc; } frame;
    auto& CurrentFrame(){return frame;}
    struct PreparedSlot {};
    PreparedSlot prepared_[2][kPsTextures]{};
    bool targets_prepared_=false;
    std::vector<std::pair<const State*,const DrawArgs*>> batch_;
    Pool lane_pool_;
    D3D12Backend() {
        for (size_t i=0;i<kLanes;++i) {
            auto& lane=lanes_[i];
            lane=std::make_unique<Lane>();
            if (i) {
                lane->view_base=kRenderLaneViews+uint32_t(i-1)*kBatchLaneViews;
                lane->view_count=kBatchLaneViews;
            }
        }
    }
    void ClearPrepared(){}
    void Prepare(const State& s) { if (forceSwitch && s.id==12) ++sampler_switches_; }
    void NextSamplerHeap() { ++sampler_switches_; samplers_used_=0; }
    bool BatchesDraws() {return true;}
    void Rebind(){}
    Lane& L(){return active?*active:*lanes_[0];}
    bool OnRenderThread(){return !active;}
    void Submit(bool wait){
        CHECK(wait && OnRenderThread());
        ++submits;
        for(auto& lane:lanes_) {
            lane->views[frame_%kFrames]=0;
            lane->high=0;
        }
    }
    void RecordLane(Lane& lane,size_t first,size_t end,const DrawFinish& finish){
        active=&lane;
        for(size_t i=first;i<end;++i){
            if (finish) finish(i);
            Draw(*batch_[i].first,*batch_[i].second);
        }
        active=nullptr;
    }
    void ReserveViews(uint32_t);
    uint32_t AllocViews(uint32_t);
    bool ReserveBatch(size_t,size_t);
    void DrawBatch(size_t,const DrawSource&,const DrawFinish&);
    void Draw(const State& s,const DrawArgs& a) override {
        CHECK(s.id==a.id);
        // @@PREFLIGHT@@
        auto& lane=L();
        auto checkSlot=[&](uint32_t n) {
            auto start=AllocViews(n);
            auto first=uint32_t(frame_%kFrames)*kViewsPerFrame + lane.view_base;
            CHECK(start>=first && start-first+n<=lane.view_count);
            const auto off=start-first;
            if(off<lane.high) ++lane.overlaps;
            lane.high=std::max(lane.high,off+n);
        };
        checkSlot(1+kVsTextures);
        checkSlot(kPsTextures);
        ++lane.draws;
    }
    uint64_t run(size_t n) {
        std::vector<State> s(n);
        std::vector<DrawArgs> a(n);
        std::vector<unsigned> finishes(n);
        size_t gets=0;
        DrawBatch(n,[&](size_t i,const State*& p,const DrawArgs*& q){
            CHECK(i==gets++);
            s[i].id=a[i].id=i;
            p=&s[i];q=&a[i];
        },[&](size_t i){ ++finishes[i]; });
        CHECK(gets==n && std::all_of(finishes.begin(),finishes.end(),[](auto n){return n==1;}));
        return gets;
    }
};
// @@DESCRIPTORS@@
// @@DRAWBATCH@@
}

void exerciseDescriptors(){
    batch::D3D12Backend d;
    std::mt19937 rng(132);
    uint64_t count=0;
    for(int row=0;row<4096;++row) {
        if (row%48==0) {
            d.Submit(true);
            d.frame_++;
        }
        d.forceSwitch = (row%139)==7;
        count+=d.run(128+rng()%385);
    }
    count+=d.run(9000); // exceeds a single full worker partition
    count+=d.run(6500);
    uint64_t overlaps=0, draws=0;
    for(auto& lane:d.lanes_) {
        overlaps+=lane->overlaps;
        draws+=lane->draws;
    }
    CHECK(draws==count);
    CHECK(FIXED ? overlaps==0 && d.batch_waits_>0 && d.owner_waits_>0 && d.serial_batches_>0 : overlaps>0);
    std::printf("%s draws=%llu recorded=%llu overlapAllocations=%llu ownerWaits=%llu workerWaits=%llu serialSamplerBatches=%llu\n",
            FIXED?"fixed":"prior",count,draws,overlaps,d.owner_waits_,d.batch_waits_,d.serial_batches_);
}

// @@TEXTURES@@
namespace texturedumper {uint32_t Generation(){return 1;}}
constexpr uint32_t kWatchAfter = 240;
bool WatchPages(Texture&){return false;}
bool Unwritten(Texture&){return false;}
DXGI_FORMAT HostTextureFormat(const xenos::TextureFetch& t){return xenos::Info(t.format).host;}
uint64_t GuestHash(const xenos::TextureFetch&, const std::vector<xenos::Level>&) {return 100;}
struct D3D12Backend {
    Warp& w;
    ComPtr<ID3D12Device> dev_;
    ComPtr<ID3D12Fence> fence_;
    uint64_t fence_value_=0,presents_=1,failed_targets_=0,failed_resolves_=0,targets_retired_=0,readback_retired_=0;
    float scale_=1;
    Extension* ext_=nullptr;
    Target* cap_rt_=nullptr;
    bool cap_=false,targets_prepared_=false,owner=true;
    std::vector<ComPtr<ID3D12Resource>> retired;
    std::vector<uint32_t> free_rtv_,free_dsv_;
    struct ResidentTarget:Target { uint64_t touched=0; };
    std::unordered_map<uint64_t,ResidentTarget> targets_;
    std::unordered_map<const Target*,int> span_clears_;
    std::unordered_map<uint64_t,Resolved> resolved_;
    std::unordered_multimap<uint64_t,Resolved> spare_resolved_;
    std::unordered_map<uint32_t,CpuRead> cpu_reads_;
    std::vector<std::unique_ptr<StreamPage>> stream_pages_;
    std::unordered_map<uint64_t,Texture> textures_;
    uint64_t failed_textures_=0,upload_calls_=0;
    bool fail_upload_=false;
    void CheckBytes(Texture&,const xenos::TextureFetch&,const std::vector<xenos::Level>&);
    Texture* EnsureTexture(const xenos::TextureFetch&);
    void LatchPackKey(Texture&,const xenos::TextureFetch&) {}
    void LatchPackImage(Texture&) {}
    void UploadTexture(Texture&,const xenos::TextureFetch&) {
        ++upload_calls_;
#if FIXED
        if(fail_upload_)throw UploadUnavailable{};
#endif
    }
    std::vector<int> texture_views_;
    uint32_t texture_view_resets_=0;
    struct ViewCache { std::vector<int> texture_views; uint32_t view_resets=0; };
    std::array<ViewCache*,1> lanes_{};
    ViewCache views;
    ComPtr<IDXGIAdapter3> video_adapter_;
    Resolved dead_resolve_{};
    struct Lane { ComPtr<ID3D12GraphicsCommandList> cl; struct { bool valid=true; } binds; } lane;
    D3D12Backend(Warp& hardware) : w(hardware),dev_(w.device),fence_(w.fence) {
        lane.cl=w.cl;
        lanes_[0]=&views;
    }
    Lane& L(){return lane;}
    bool OnRenderThread() const {return owner;}
    void Release(ComPtr<ID3D12Resource> r){if(r)retired.push_back(std::move(r));}
    uint32_t HostSamples(uint32_t n){return n;}
    void Unbind(){lane.binds.valid=false;}
    D3D12_CPU_DESCRIPTOR_HANDLE Rtv(uint32_t i){
        return {w.rtv->GetCPUDescriptorHandleForHeapStart().ptr+i*dev_->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV)};
    }
    D3D12_CPU_DESCRIPTOR_HANDLE Dsv(uint32_t i){
        return {w.dsv->GetCPUDescriptorHandleForHeapStart().ptr+i*dev_->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_DSV)};
    }
    void Transition(ID3D12Resource*,D3D12_RESOURCE_STATES&,D3D12_RESOURCE_STATES);
    Target* EnsureTarget(const Surface&,bool,uint32_t,uint32_t);
    Resolved& EnsureResolved(uint64_t,DXGI_FORMAT,uint32_t,uint32_t,uint32_t=1);
    void RetireResolved(uint64_t);
    void DropSpare(std::unordered_multimap<uint64_t,Resolved>::iterator);
    void DropResolved(uint32_t);
    void RetireSurfaces(bool,bool,uint64_t);
    void RetireTextures();
    void LatchCpuRead(const uint32_t*);
    void ReadBackResolve(CpuRead&,Resolved&);
    void LandCpuReads();
    Resolved* FindResolved(const xenos::TextureFetch&,const TextureBinding&,ShaderStage,uint32_t);
    ComPtr<ID3D12Resource> PlaceTexture(Texture&,const D3D12_RESOURCE_DESC&,D3D12_RESOURCE_STATES);
    void verifySlots(){
        std::unordered_set<uint32_t> seen;
        for(auto i:free_rtv_) CHECK(seen.insert(i).second);
        for(auto& [key,r]:resolved_) CHECK(r.has_view && r.res && seen.insert(r.view).second);
        for(auto& [key,r]:spare_resolved_) CHECK(r.has_view && r.res && seen.insert(r.view).second);
        for(auto& [key,t]:targets_) if(!t.depth) CHECK(t.res && seen.insert(t.view).second);
        CHECK(seen.size()==64);
    }
};
unsigned writes=0;
void WriteTexels(const uint8_t*,uint32_t,float,const xenos::TextureFetch&){++writes;}
// @@BARRIERS@@
// @@ENSURETARGET@@
// @@RESOLVES@@
// @@FINDRESOLVED@@
// @@RETIRE@@
// @@RETIRE_TEXTURES@@
// @@PLACEMENT@@
// @@TEX_LOOKUP@@
// @@TEX_BYTES@@
// @@READBACK@@
// @@LAND@@

void exerciseLongSession(Warp& w) {
    D3D12Backend d(w);
    for(unsigned i=0;i<64;i++)d.free_rtv_.push_back(i);
    for(unsigned i=0;i<16;i++)d.free_dsv_.push_back(i);
    auto& read=d.cpu_reads_[0x12000];
    read.buffer[0]=w.staging(1024*1024);
    read.fence[0]=1;
    constexpr uint64_t footprint=65536;
    constexpr uint32_t live=24;
    auto add=[&](uint64_t id){
        auto& tex=d.textures_[id];
        tex.checked=d.presents_;
        uint64_t offset=0;
        for(auto& page:d.stream_pages_)if(page->alloc.take(footprint,footprint,offset)) {
            tex.page=page.get();
            break;
        }
        if(!tex.page) {
            auto& page=d.stream_pages_.emplace_back(std::make_unique<StreamPage>());
            CHECK(page->alloc.take(footprint,footprint,offset));
            tex.page=page.get();
        }
        tex.range={offset,footprint};
    };
    for(unsigned i=0;i<live;++i)add(i);
    size_t maxPages=0,peakEntries=0;
    for(uint64_t f=1;f<=108000;++f) {
        d.presents_=f;
        for(unsigned i=0;i<live;++i)d.textures_.at(i).checked=f;
        add(live+2*f);
        add(live+2*f+1);
        if(f%5000==0) {
            d.texture_views_.resize(kTextureViews);
            d.views.texture_views.resize(300);
        }
        d.RetireTextures();
        if(f==900) {
            CHECK(read.buffer[0]); // age never wins over an in-flight fence
            read.fence[0]=0;
        }
        if(f%5000==0)CHECK(d.texture_views_.empty() && d.views.texture_views.empty());
        maxPages=std::max(maxPages,d.stream_pages_.size());
        peakEntries=std::max(peakEntries,d.textures_.size());
        if(f%60==0) {
            uint64_t bytes=0;
            for(auto& page:d.stream_pages_)bytes+=page->alloc.used;
            CHECK(bytes==d.textures_.size()*footprint);
            for(unsigned i=0;i<live;++i)CHECK(d.textures_.at(i).checked==f);
        }
    }
    CHECK(maxPages<=3 && peakEntries<=live+2*660);
    d.presents_+=660;
    d.RetireTextures();
    CHECK(d.textures_.empty() && d.stream_pages_.empty());
    CHECK(bool(read.buffer[0])!=bool(FIXED));
    std::printf("%s simulatedFrames=108000 streamingAllocations=216000 hotTextures=24 peakPages=%zu peakEntries=%zu finalPages=0 staleReadbackBytes=%u\n",
        FIXED?"fixed":"prior",maxPages,peakEntries,read.buffer[0]?1048576u:0);
}

void exerciseGpu(Warp& w) {
    geometry::oversized(w);
    exerciseLongSession(w);
    {
        D3D12Backend cache(w);
        xenos::TextureFetch t{};
        t.base=0x20000;
        t.format=xenos::TexFormat(6);
        t.width=t.height=t.pitch=64;
        auto* linear=cache.EnsureTexture(t);
        CHECK(linear && cache.EnsureTexture(t)==linear && cache.upload_calls_==1);
        t.tiled=true;
        auto* tiled=cache.EnsureTexture(t);
        t.endian=xenos::Endian::Swap8In32;
        auto* swapped=cache.EnsureTexture(t);
        CHECK(tiled && swapped);
        CHECK(FIXED ? tiled!=linear && swapped!=tiled && swapped!=linear && cache.textures_.size()==3 :
                      tiled==linear && swapped==linear && cache.textures_.size()==1);
        std::printf("%s sameAddressTextureLayouts=%zu\n",FIXED?"fixed":"prior",cache.textures_.size());
#if FIXED
        t.base=0x30000;
        cache.fail_upload_=true;
        CHECK(!cache.EnsureTexture(t) && !cache.EnsureTexture(t) && cache.upload_calls_==4);
        cache.fail_upload_=false;
        ++cache.presents_;
        CHECK(cache.EnsureTexture(t) && cache.upload_calls_==5);
        ++cache.presents_;
        CHECK(cache.EnsureTexture(t) && cache.upload_calls_==5);
        std::printf("fixed incompleteTextureHidden=1 nextFrameRetry=1 redundantUpload=0\n");
#endif
    }
    D3D12Backend d(w);
    d.free_rtv_={1,0};
    d.free_dsv_={0};
    auto* a=d.EnsureTarget(Surface{1,0,1,16},false,16,16);
    auto* b=d.EnsureTarget(Surface{2,0,1,16},false,16,16);
    auto* z=d.EnsureTarget(Surface{1,0,1,16},true,16,16);
    CHECK(a && b && z && a->view!=b->view);
    auto* extra=d.EnsureTarget(Surface{3,0,1,16},false,16,16);
    auto* extraZ=d.EnsureTarget(Surface{2,0,1,16},true,16,16);
    const int aliases=int(extra && extra->view==a->view)+int(extraZ && extraZ->view==z->view);
    CHECK(FIXED ? !extra && !extraZ : aliases==2);
    w.submit();
    TestDevice dev{w.device.Get(),1u<<20};
    UploadChunks ring;
    auto offset=Room(&dev,ring,128,16,kUploadSize);
    const bool invalid=ring.list.empty() || !ring.list[ring.at].map || !ring.list[ring.at].res;
    CHECK(invalid!=bool(FIXED));
    uint64_t idle=0;
    UploadChunks staging;
    dev.limit=UINT64_MAX;
    Take(staging, Room(&dev,staging,65536,512,1ull<<20),65536);
    for(int i=0;i<700;++i)Recycle(staging);
    for(auto& c:staging.list)idle+=c.size;
    CHECK(FIXED ? idle==0 : idle>0);
    std::printf("%s duplicateCpuSlots=%d invalidChunk=%d idleUploadBytes=%llu initialFullRingsMiB=%llu\n",
        FIXED?"fixed":"prior",aliases,int(invalid),idle,((kUploadSize+(kLanes-1)*kLaneChunk+kTexelChunk)*kFrames)>>20);
#if FIXED
    CHECK(upload_fallbacks==1 && ring.list[0].size==65536);
    auto first=Take(ring,offset,128);
    std::memset(first.cpu,0x55,128);
    dev.limit=0;
    bool caught=false;
    try{Room(&dev,ring,65536,512,kUploadSize);} catch(const UploadUnavailable&){caught=true;}
    CHECK(caught && upload_failures==1 && ring.list.size()==1 && ring.at==0 && first.cpu[1]==0x55);
    dev.limit=UINT64_MAX;
    auto next=Take(ring,Room(&dev,ring,128,512,65536),128);
    CHECK(next.offset==512 && next.res==first.res);
    for(int i=0;i<700;++i) Recycle(ring,true);
    CHECK(ring.list.size()==1 && ring.list[0].res.Get()==first.res);
    d.presents_=kFrames+1;
    d.RetireSurfaces(true,true,20);
    CHECK(d.targets_.size()==3);
    d.presents_++;
    d.RetireSurfaces(true,true,20);
    CHECK(d.targets_.empty() && d.free_rtv_.size()==2 && d.free_dsv_.size()==1);
    for(uint32_t i=2;i<64;i++)d.free_rtv_.push_back(i);
    std::mt19937 random(7);
    for(int i=0;i<3000;++i) {
        const auto key=1u+random()%16;
        auto& r=d.EnsureResolved(key,DXGI_FORMAT_R8G8B8A8_UNORM,16u+(random()%4)*4,16);
        CHECK(r.res && r.used==d.presents_);
        if ((i%11)==0) d.DropResolved(1u+random()%16);
        if ((i%23)==0) {
            ++d.presents_;
            d.RetireResolved(8);
            d.retired.clear(); // never referenced by a command list
        }
        d.verifySlots();
    }
    d.presents_+=1000;
    d.RetireResolved(20);
    d.verifySlots();
    CHECK(d.free_rtv_.size()==64);
    d.retired.clear();

    auto& r=d.EnsureResolved(0x10000,DXGI_FORMAT_R8G8B8A8_UNORM,16,16);
    TextureBinding binding{};
    binding.dimension=1;
    xenos::TextureFetch t{};
    t.base=0x10000;
    t.format=xenos::TexFormat(18);
    const auto oldUse=r.used;
    d.presents_++;
    CHECK(!d.FindResolved(t,binding,ShaderStage::Pixel,0) && r.used==oldUse);
    t.format=xenos::TexFormat(6);
    CHECK(d.FindResolved(t,binding,ShaderStage::Pixel,0)==&r && r.used==d.presents_);
    d.owner=false;
    d.presents_++;
    CHECK(d.FindResolved(t,binding,ShaderStage::Pixel,0)==&r && r.used==d.presents_-1);
    d.owner=true;

    uint32_t fetch[6]{0,0x10000u|6u,15u|(15u<<13),0,0,1u<<9};
    d.LatchCpuRead(fetch);
    auto& read=d.cpu_reads_.at(t.base);
    d.fence_value_=w.done;
    d.ReadBackResolve(read,r);
    CHECK(read.fence[0] && read.buffer[0]);
    ++fetch[2];
    d.LatchCpuRead(fetch);
    --fetch[2];
    d.LatchCpuRead(fetch);
    d.presents_+=300;
    d.RetireSurfaces(true,false,20);
    CHECK(read.buffer[0]);
    w.submit();
    d.LandCpuReads();
    CHECK(!read.fence[0] && writes==0);
    d.RetireSurfaces(true,false,20);
    CHECK(!read.buffer[0]);
    d.fence_value_=w.done;
    d.ReadBackResolve(read,r);
    fetch[3]^=1u<<19;
    d.LatchCpuRead(fetch); // filtering alone must preserve the transfer
    w.submit();
    d.LandCpuReads();
    CHECK(writes==1 && !read.fence[1]);

    // Upload tightly packed pixels, copy them through an actual placed
    // texture, wait for a real WARP fence, then reuse the same heap range.
    const auto desc=TextureDesc(DXGI_FORMAT_R8G8B8A8_UNORM,32,32);
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};
    UINT64 bytes=0;
    w.device->GetCopyableFootprints(&desc,0,1,0,&fp,nullptr,nullptr,&bytes);
    auto output=w.staging(bytes);
    uint64_t compared=0;
    for (unsigned j=0;j<128;++j) {
        Texture tex;
        tex.res=d.PlaceTexture(tex,desc,D3D12_RESOURCE_STATE_COPY_DEST);
        CHECK(tex.res && tex.page && tex.range.start==0);
        auto upload=Take(ring,Room(&dev,ring,bytes,512,65536),bytes);
        for(unsigned y=0;y<32;++y)for(unsigned x=0;x<128;++x)
            upload.cpu[y*fp.Footprint.RowPitch+x]=uint8_t(y*7+x*3+j);
        D3D12_TEXTURE_COPY_LOCATION loc{tex.res.Get(),D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX,{}};
        D3D12_TEXTURE_COPY_LOCATION in{upload.res,D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,{}};
        in.PlacedFootprint=fp;
        in.PlacedFootprint.Offset=upload.offset;
        w.cl->CopyTextureRegion(&loc,0,0,0,&in,nullptr);
        d.Transition(tex.res.Get(),tex.state,D3D12_RESOURCE_STATE_COPY_SOURCE);
        D3D12_TEXTURE_COPY_LOCATION out{output.Get(),D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,{}};
        out.PlacedFootprint=fp;
        w.cl->CopyTextureRegion(&out,0,0,0,&loc,nullptr);
        w.submit();
        uint8_t* result=nullptr;
        OK(output->Map(0,nullptr,reinterpret_cast<void**>(&result)));
        for(unsigned y=0;y<32;++y)for(unsigned x=0;x<128;++x) {
            CHECK(result[y*fp.Footprint.RowPitch+x]==uint8_t(y*7+x*3+j));
            ++compared;
        }
        output->Unmap(0,nullptr);
        tex.res.Reset();
        CHECK(tex.page->alloc.give(tex.range.start,tex.range.size));
        tex.page->reused=true;
        Recycle(ring,true);
    }
    CHECK(d.stream_pages_.size()==1 && d.stream_pages_[0]->alloc.used==0);
    std::printf("fixed WARP uniqueSlotChecks=3000 retiredTargets=%llu retiredReads=%llu fallbacks=%llu injectedFailures=%llu wrongLayoutWrites=0 validWrites=%u reusedTextureCopies=128 byteChecks=%llu\n",
        d.targets_retired_,d.readback_retired_,upload_fallbacks.load(),upload_failures.load(),writes,compared);
#endif
}
