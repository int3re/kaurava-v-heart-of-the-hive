#pragma once
#include "session19.hpp"
#include <array>

namespace vc::session19 {
// Local, allow-listed geometry. No path or map bytes from a network packet.
// A square of 255x255 addresses is centred on the battle, using the SAME
// metres per address along both axes. Shorter fields have inert margins.
class Terrain20 {
    Str cells;
    std::array<uint8_t,33*33> levels{};
    uint32_t site;
    bool valid(uint32_t q,uint32_t half) const {
        return q<255 && (q>127?q-127:127-q)*span() <= (half-2)*127;
    }
    uint32_t cell(uint32_t q,uint32_t half) const {
        // floor((half + (q-127) * span/127)/2) in unsigned arithmetic.
        // valid() implies a positive numerator and an in-bounds PFDR cell.
        return (half*127+q*span()-127*span())/254;
    }
public:
    Terrain20(Bytes stem,Bytes file):site(detail::site26(stem,true)) {
        expect(site<detail::fields26.size() && file.size()<=8*1024*1024,"unknown campaign map");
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
        auto world=in.tail;
        descend("FOLDTERR",2000);
        descend("FOLDTFAC",2000);
        descend("FOLDCHAN",2001);
        descend("DATAHMAP",2000);
        // HMAP covers twice the width and depth of the playable area.
        // The middle half is sampled for drawing only. Never infer passability.
        const auto w=halfX(),d=halfZ(),stride=2*w+1;
        uint64_t stamp=digest(in.tail);
        expect(in.number()==stride && in.number()==2*d+1 && in.tail.size()==stride*(2*d+1),
               "unexpected elevation size");
        for(uint32_t j=0;j<33;++j) for(uint32_t i=0;i<33;++i)
            levels[j*33+i]=uint8_t(in.tail[(d/2+j*d/32)*stride+w/2+i*w/32]);
        in.tail=world;
        descend("FOLDMSTC",2000);
        descend("FOLDPFDR",2001);
        descend("DATAPRMP",2000);
        stamp=coop::hash64(in.tail.data(),in.tail.size(),stamp);
        expect(in.number()==w && in.number()==d && in.number()==0x40000000 &&
               in.number()==1 && in.number()==7 && in.tail.size()==w*d,"unexpected path grid");
        for(auto c:in.tail) expect(c==0 || c==1 || c==3 || c==5 || c==7,"unknown clearance");
        expect(stamp==detail::fields26[site].stamp,"different campaign geometry");
        cells=Str(in.tail);
    }
    const auto& elevation() const { return levels; }
    uint32_t territory() const { return site; }
    uint32_t halfX() const { return detail::fields26[site].halfX; }
    uint32_t halfZ() const { return detail::fields26[site].halfZ; }
    uint32_t span() const { return std::max(halfX(),halfZ())-2; }
    bool inside(uint32_t x,uint32_t z) const {
        return valid(x,halfX()) && valid(z,halfZ());
    }
    bool open(uint32_t x,uint32_t z) const {
        return inside(x,z) && cells[cell(z,halfZ())*halfX()+cell(x,halfX())]!=0;
    }
};
} // namespace vc::session19
