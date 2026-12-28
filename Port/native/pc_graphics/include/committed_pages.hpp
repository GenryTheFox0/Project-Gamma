#pragma once
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>

namespace pc_graphics {
// For page-file backed SEC_RESERVE mappings. Once committed, a page in the
// shared section stays committed while the section exists. Bind the lifetime
// of this object to one section. Addresses are offsets in its backing store,
// not addresses in any one view. No access permissions are inferred.
template<std::size_t Bytes,std::size_t Page=4096>
class SharedCommitment {
    static_assert(Page && (Page&(Page-1))==0 && Bytes%Page==0);
    using Word=std::atomic<std::uint64_t>;
    std::array<Word,(Bytes/Page+63)/64> words_{};
public:
    bool known(std::size_t offset)const noexcept{
        if(offset>=Bytes)return false;
        const auto page=offset/Page;
        return (words_[page/64].load(std::memory_order_acquire)>>(page%64))&1u;
    }
    bool publish(std::size_t offset,std::size_t length)noexcept{
        if(!length || offset>=Bytes || length>Bytes-offset)return false;
        std::size_t first=offset/Page,last=(offset+length-1)/Page;
        const auto all=~std::uint64_t{};
        for(auto w=first/64;w<=last/64;++w){
            const auto lo=(w==first/64?first%64:0);
            const auto hi=(w==last/64?last%64:63);
            words_[w].fetch_or((all<<lo)&(all>>(63-hi)),std::memory_order_release);
        }
        return true;
    }
};

// For private spans, callers must publish a new epoch on every mapping
// change. Misses are authoritative only for that version. Thread-local so
// readers never take a lock or serialize the render worker and producer.
template<std::size_t Slots=512>
class RangeLookup {
    static_assert(Slots && !(Slots&(Slots-1)));
    struct Record {std::uintptr_t base,limit; std::uint64_t epoch; bool committed;};
    std::array<Record,Slots> data_{};
    static std::size_t index(std::uintptr_t value)noexcept{
        const auto key=value>>12;
        return (key^(key>>9)^(key>>17))&(Slots-1);
    }
public:
    bool find(std::uintptr_t p,std::uint64_t version,bool& result)const noexcept{
        const auto& r=data_[index(p)];
        if(version!=r.epoch||p<r.base||p>=r.limit)return false;
        result=r.committed;return true;
    }
    void add(std::uintptr_t p,std::uintptr_t first,std::size_t size,std::uint64_t version,bool yes)noexcept{
        if(first>p || p-first>=size || size>UINTPTR_MAX-first)return;
        data_[index(p)]={first,first+size,version,yes};
    }
};
}
