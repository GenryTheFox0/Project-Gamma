#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

// The GPU owns the range until its last referencing frame is retired.
// No texture metadata or pointers are embedded in these ranges.
namespace gamma4 {
struct Span { uint64_t start, size; };
struct PagePool {
    static constexpr uint64_t capacity=32ull<<20;
    std::vector<Span> holes{{0,capacity}};
    uint64_t used=0;
    bool take(uint64_t bytes,uint64_t alignment,uint64_t& offset) {
        if(!bytes || !alignment || (alignment & (alignment-1)) || bytes>capacity-used)return false;
        for(size_t i=0;i<holes.size();++i){
            const auto v=holes[i];
            const auto at=(v.start+alignment-1)&~(alignment-1);
            const auto end=v.start+v.size;
            if(at>end || bytes>end-at)continue;
            const auto after=at+bytes;
            if(at>v.start){
                holes[i].size=at-v.start;
                if(after<end)holes.insert(holes.begin()+i+1,Span{after,end-after});
            }else if(after==end)holes.erase(holes.begin()+i);
            else holes[i]={after,end-after};
            offset=at; used+=bytes; return true;
        }
        return false;
    }
    bool give(uint64_t at,uint64_t bytes) {
        if(!bytes || bytes>used || at>capacity-bytes)return false;
        auto it=std::lower_bound(holes.begin(),holes.end(),at,[](Span v,uint64_t p){return v.start<p;});
        if(it!=holes.end() && at+bytes>it->start)return false;
        if(it!=holes.begin() && (it-1)->start+(it-1)->size>at)return false;
        used-=bytes;
        if(it!=holes.begin() && (it-1)->start+(it-1)->size==at){
            auto& prev=*(it-1); prev.size+=bytes;
            if(it!=holes.end() && at+bytes==it->start){prev.size+=it->size;holes.erase(it);}
        }else if(it!=holes.end() && at+bytes==it->start){
            it->start=at; it->size+=bytes;
        }else holes.insert(it,Span{at,bytes});
        return true;
    }
};
}
