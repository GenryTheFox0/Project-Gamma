// The Python verifier obtains decoded blocks independently from both
// installed indexes. Fixtures are streamed via stdin, never emitted to disk.
#include <fcntl.h>
#include <io.h>
void originalBuildings(){
    namespace b=gamma_city::buildings;
    loaded=desktop;
    _putenv_s("GAMMA_QA_CITY_LOD","0");
    diagnostics=true;
    assert(!b::enabled());
    diagnostics=false;
    assert(b::enabled());
    std::puts("PASS comparison suppresses building substitution in QA only");
}
void buildingTests(){
    namespace b=gamma_city::buildings;
    diagnostics=false;
    loaded=desktop;
    for(const auto& item:b::pairs){
        b::begin();
        b::received(item.low,item.lowBytes);b::received(item.high,item.highBytes+1);
        b::finish();
        assert(b::choose(item.low,1)==item.low);
        b::begin();
        b::received(item.low,item.lowBytes);b::received(item.high,item.highBytes);
        assert(b::choose(item.low,1)==item.low);
        b::finish();
        for(unsigned kind:{0u,2u,3u})assert(b::choose(item.low,kind)==item.low);
        assert(b::choose(item.low,1)==item.high&&b::choose(item.high,1)==item.high);
        loaded=desktop;loaded[2]=125;
        assert(b::choose(item.low,1)==item.low);
        loaded=original;
        assert(b::choose(item.low,1)==item.low);
        loaded=desktop;
        b::begin();b::finish();
        assert(b::choose(item.low,1)==item.low);
    }
    diagnostics=false;
    std::puts("PASS 57 building pairs, both models required in same city generation; stock, blocks, streets and empty sets unchanged");
}
void datasetTests(){
    namespace b=gamma_city::buildings;
    buildingTests();
    assert(_setmode(_fileno(stdin),_O_BINARY)>=0);
    for(unsigned lang=0;lang<2;++lang){
        witnesses.store(0);
        for(unsigned block=0;block<5;++block){
            if(block==2){
                diagnostics=true;
                loaded=desktop;
                uint32_t first[3];
                assert(std::fread(first,sizeof(first),1,stdin)==1&&first[1]==65536);
                std::vector<uint8_t> data(32+first[1]);
                assert(std::fread(data.data()+32,first[1],1,stdin)==1);
                auto before=data;
                onDecoded(data.data(),32,first[0],first[1],65536);
                assert(data==before&&b::collecting.load()&&!b::complete.load());
                for(unsigned j=0;j<first[2];++j){
                    uint32_t info[2];
                    assert(std::fread(info,sizeof(info),1,stdin)==1);
                    b::received(info[0],info[1]);
                }
                assert(std::popcount(b::highLoaded.load()&b::lowLoaded.load())==57);
            }
            uint32_t header[2];
            assert(std::fread(header,sizeof(header),1,stdin)==1);
            const auto packed=header[0],length=header[1];
            assert(length>0&&length<=65536);
            std::vector<uint8_t> member(length+64,0xa5);
            assert(std::fread(member.data()+32,length,1,stdin)==1);
            for(const auto& preset:{original,desktop,maximum}){
                loaded=preset;
                auto expected=member;
                assert(std::fread(expected.data()+32,length,1,stdin)==1);
                auto test=member;
                onDecoded(test.data(),32,packed,length,65536);
                assert(test==expected);
                onDecoded(test.data(),32,packed,length,65536);
                assert(test==expected);
                assert(member==expected||preset!=original);
            }
            auto test=member;
            auto* start=test.data()+32;
            assert(!applyDataset(start,packed,length,65535));
            assert(!applyDataset(start,packed,length-1,65536));
            assert(!applyDataset(start,packed+1,length,65536));
            loaded[0]=7000;
            assert(!applyDataset(start,packed,length,65536));
            assert(test==member);
            loaded=desktop;
            for(uint32_t pos:{0u,length/2,length-1}){
                start[pos]^=0x40;
                assert(!applyDataset(start,packed,length,65536));
                start[pos]^=0x40;
                assert(test==member);
            }
        }
        assert(witnesses.load()==(levelSource|blockSource|skySource));
        assert(!b::collecting.load()&&b::complete.load());
        for(const auto& item:b::pairs)assert(b::choose(item.low,1)==item.high);
        diagnostics=false;
        std::printf("PASS %s DATASETS: 5 decoded chunks, stock/PC/max, exact bytes, second pass, malformed blocks rejected\n",lang?"USA":"RU");
    }
    assert(std::fgetc(stdin)==EOF);
}
