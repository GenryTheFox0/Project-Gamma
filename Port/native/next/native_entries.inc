// Build once, before the first thread runs. Sorted order is not required.
namespace gamma_entry {
Page pages[pageCount]{};
Branch branches[edges]{};
static std::vector<Entry> addresses;
static bool add(uint32_t token)noexcept {
    const auto delta=token-code;
    if(delta>=end-code || (delta&3u))return false;
    auto& bits=pages[delta>>8].bits;
    const uint64_t bit=uint64_t(1)<<((delta>>2)&63u);
    if(bits&bit)return false;
    bits|=bit;
    return true;
}
static bool finish(size_t number) {
    addresses.resize(number);
    size_t i=0;
    for(auto& page:pages){
        if(i>number)return false;
        page.start=addresses.data()+i;
        i+=count(page.bits);
    }
    return i==number;
}
static void install(uint32_t token,Entry fn)noexcept {
    const auto delta=token-code;
    const auto& page=pages[delta>>8];
    const uint64_t bit=uint64_t(1)<<((delta>>2)&63u);
    page.start[count(page.bits&(bit-1))]=fn;
}
static size_t linkEdges(uint32_t (*read)(uint32_t))noexcept {
    size_t n=0;
    for(size_t i=0;i<edges;++i){
        auto token=read(first+uint32_t(16*i));
        if(!token)continue;
        Entry fn=plain(token);
        if(!fn)return size_t(-1);
        branches[i]={fn,token};
        ++n;
    }
    return n;
}
static size_t bytes()noexcept {
    return sizeof(pages)+sizeof(branches)+addresses.capacity()*sizeof(Entry);
}
}
