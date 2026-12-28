#include "page_pool.hpp"
#include <random>
#include <cassert>
int main(){
    using namespace gamma4;
    PagePool p;
    std::vector<Span> live;
    std::mt19937 rng(6534);
    for(unsigned t=0;t<120000;++t){
        const auto align=(rng()&1)?4096ull:65536ull;
        const auto bytes=(rng()%48+1)*align;
        uint64_t off;
        if(live.empty()||((rng()%100)<54 && p.take(bytes,align,off))){
            if(live.empty())assert(p.take(bytes,align,off));
            assert(off%align==0 && off+bytes<=p.capacity);
            for(auto& q:live) assert(off+bytes<=q.start || off>=q.start+q.size);
            live.push_back({off,bytes});
        }else{
            unsigned j=rng()%live.size();
            auto q=live[j];assert(p.give(q.start,q.size));assert(!p.give(q.start,q.size));
            live[j]=live.back();live.pop_back();
        }
        uint64_t sum=0,last=0;
        for(auto& q:p.holes){ assert(q.size && q.start>=last && q.start+q.size<=p.capacity); last=q.start+q.size;sum+=q.size;}
        assert(sum+p.used==p.capacity);
    }
    for(auto& q:live)assert(p.give(q.start,q.size));
    assert(!p.used && p.holes.size()==1 && p.holes[0].size==p.capacity);
}