// Local line-oriented test adapter only. Test controls and peer packets have
// separate entry points. No socket, game process, controller or save-file API.
#include "host17.hpp"
#include <iostream>
#include <memory>
namespace {
using namespace vc::lab17;
using vc::expect;

class Adapter {
    bool isHost;
    std::unique_ptr<Host> host;
    std::unique_ptr<Guest> guest;
    static Str verdict(bool accepted) { return accepted?"OK":"NO"; }
public:
    explicit Adapter(bool mode):isHost(mode){}
    Str invoke(const Str& line) {
        Fields f(line);
        auto action=f.word();
        if(action=="OPEN") {
            expect(!host && !guest,"already open");
            Link link{f.wide(),f.wide(),f.wide(),f.word(),f.word()};
            auto floor=f.wide();
            Str map=bytes(f.word()); f.end();
            if(isHost) {
                expect(floor==1,"new host needs a fresh session");
                host=std::make_unique<Host>(link,std::move(map));
            }
            else guest=std::make_unique<Guest>(link,map,floor);
            return "OK";
        }
        expect(host || guest,"open first");
        if(action=="SHOW") { f.end(); return isHost?host->state():guest->state(); }
        if(action=="PEER") {
            auto from=f.wide();
            if(isHost) {
                auto tag=f.word();
                if(tag=="ACK17") return verdict(host->confirm(from,readReceipt(f)));
                if(tag=="MOVE17") return verdict(host->apply(from,readOrder(f)));
                return "NO";
            }
            Str payload;
            std::getline(f.in >> std::ws,payload);
            return guest->receive(from,payload);
        }
        if(isHost) {
            if(action=="LOST") {
                auto peer=f.wide(), connection=f.wide(); f.end();
                return verdict(host->disconnect(peer,connection));
            }
            if(action=="START") {
                auto peer=f.wide(), serial=f.wide();
                Str battle=bytes(f.word()); f.end();
                // Fixture supplies unsorted unit IDs, including an opponent.
                return verdict(host->start(peer,serial,battle,5,{{14,5},{90,7},{11,5},{13,5},{12,5}}));
            }
            if(action=="PRODUCED") {
                auto serial=f.wide();
                auto id=f.number(), slot=f.number(), owner=f.number(); f.end();
                return verdict(host->produced(serial,{id,slot},owner));
            }
            if(action=="RETIRED") {
                auto serial=f.wide();
                auto id=f.number(),slot=f.number();
                f.end(); return verdict(host->retired(serial,{id,slot}));
            }
            if(action=="END") {
                auto peer=f.wide(), serial=f.wide(); f.end();
                return verdict(host->end(peer,serial));
            }
            if(action=="MAP") {
                auto peer=f.wide(), serial=f.wide();
                Str map=bytes(f.word()); f.end();
                return verdict(host->resume(peer,serial,std::move(map)));
            }
        } else {
            if(action=="EXPECT") {
                Str map=bytes(f.word()); f.end();
                guest->expectMap(map); return "OK";
            }
            if(action=="ORDER") {
                auto id=f.number(), target=f.number(); f.end();
                return guest->issue(id,target);
            }
        }
        return "NO";
    }
};
}
int main(int argc,char** argv) {
    if(argc!=2 || (std::string(argv[1])!="host" && std::string(argv[1])!="guest")) return 2;
    Adapter endpoint(std::string(argv[1])=="host");
    std::string line;
    while(std::getline(std::cin,line)) {
        if(line=="QUIT") return 0;
        try { auto answer=endpoint.invoke(line); std::cout<<answer<<std::endl; }
        catch(const std::invalid_argument&) { std::cout<<"NO"<<std::endl; }
    }
    return 0;
}
