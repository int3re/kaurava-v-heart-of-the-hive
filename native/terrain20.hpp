#pragma once
#include "session19.hpp"

namespace vc::session19 {
// Read only the host's own K5 terrain. Neither paths nor map data come from packets.
class Terrain20 {
    Str cells;
    uint32_t site;
    static uint32_t cell(uint32_t x) {
        // floor((128 + (x-127) * 126/127) / 2), with no rounding at cell edges.
        return (128u*127u + x*126u - 127u*126u)/254u;
    }
public:
    Terrain20(Bytes stem,Bytes file) {
        site=detail::k5Mission(Str("DATA:Scenarios\\SP\\")+Str(stem)).target;
        expect(site>=31 && site<=35 && file.size()<=8*1024*1024,"unknown hive map");
        Reader in{file};
        expect(in.take(16)==Bytes("Relic Chunky\r\n\x1a\0",16) &&
               in.number()==1 && in.number()==1,"invalid map signature");
        auto descend=[&](Bytes tag,uint32_t version) {
            auto child=in.find(tag);
            expect(child.version==version,"unsupported path map");
            in.tail=child.data;
        };
        descend("FOLDSCEN",2004);
        descend("FOLDWSTC",2001);
        descend("FOLDMSTC",2000);
        descend("FOLDPFDR",2001);
        descend("DATAPRMP",2000);
        expect(in.number()==128 && in.number()==128 && in.number()==0x40000000 &&
               in.number()==1 && in.number()==7 && in.tail.size()==128*128,"unexpected path grid");
        for(auto c:in.tail) expect(c==0 || c==1 || c==3 || c==5 || c==7,"unknown clearance");
        cells=Str(in.tail);
    }
    uint32_t territory() const { return site; }
    bool open(uint32_t x,uint32_t z) const {
        return x<255 && z<255 && cells[cell(z)*128+cell(x)]!=0;
    }
};
}
