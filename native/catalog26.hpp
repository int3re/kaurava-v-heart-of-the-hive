#pragma once
#include <array>
#include <cstdint>
#include <string_view>

namespace vc::detail {
enum class BattleSchema { Tables, RaceSetup, PlayerBase };

// Index = territory id in the shipped 0.18.7 campaign. Only original attacks.
// The stamp covers both grid payloads in the local scenario, not a save or a
// network identity. It detects the common error of attaching a same-size map.
// Fields are half-extents in metres, not heightfield vertex counts.
struct Field26 {
    std::string_view stem;
    const char* title;
    uint32_t halfX,halfZ;
    std::string_view marker;
    BattleSchema schema;
    uint64_t stamp;
};
inline constexpr std::array<Field26,36> fields26{{
    {"Stronghold_Imperial_Guard","Округ Дуссала",256,256,"hormagaunt",BattleSchema::RaceSetup,0x235fafba0012be77ULL},
    {"Stronghold_Sisters","Округ Сама",256,256,"termagant",BattleSchema::PlayerBase,0xdb872ed6b04b0518ULL},
    {"6P_Shakun_Coast","Побережье Шакун",256,256,"K5Landing",BattleSchema::Tables,0x7aee897ac4e7bcc1ULL},
    {"8P_Jalaganda_Lowlands","Низины Ялаганда",256,256,"K5Landing",BattleSchema::Tables,0x91344132d66e2571ULL},
    {"5P_Vyasastan","Виасастан",256,256,"K5Landing",BattleSchema::Tables,0xca567676634af3c5ULL},
    {"6P_Kaurav_City","Город Каурав",256,256,"K5Landing",BattleSchema::Tables,0x4e9707e5de7a78ffULL},
    {"Stronghold_Space_Marines","Безлюдные миры",256,256,"hormagaunt",BattleSchema::PlayerBase,0x9de25e2f1ee41114ULL},
    {"8P_Cerulea","Керулеа",256,256,"K5Landing",BattleSchema::Tables,0x164265995fc3f2f1ULL},
    {"6P_Trivian_Groves","Тривийские рощи",256,256,"K5Landing",BattleSchema::Tables,0xb048939be065ba24ULL},
    {"4P_Skerries","Шхеры",128,128,"K5Landing",BattleSchema::Tables,0x8149d05c03dc241bULL},
    {"Stronghold_Ork","Хребет Каменный коготь",256,256,"hormagaunt",BattleSchema::PlayerBase,0x9de83b6612cbf6b7ULL},
    {"8P_Clooth-na-Bare","Монсэ",256,256,"K5Landing",BattleSchema::Tables,0x2fefefc84a871788ULL},
    {"4p_Rokclaw_Foothills","Подножье Каменного когтя",256,128,"K5Landing",BattleSchema::Tables,0x85c848e8519064f5ULL},
    {"4P_Forgotten_Isles","Забытые острова",256,256,"K5Landing",BattleSchema::Tables,0x938fb77466859984ULL},
    {"Stronghold_Tau","Нан Йаной",256,256,"genestealer",BattleSchema::RaceSetup,0x2f8d1993a4c4526bULL},
    {"6P_Irridene","Ирриден",256,256,"K5Landing",BattleSchema::Tables,0xcbc3f36d6f61a307ULL},
    {"6P_Nirraein","Нирраэн",256,256,"K5Landing",BattleSchema::Tables,0xf4a249c6bfe49dd3ULL},
    {"6P_Principian_Badlands","Пустоши Принципии",256,256,"K5Landing",BattleSchema::Tables,0x5168cbb901a44553ULL},
    {"Stronghold_Eldar","Верхние пустоши",256,256,"termagant",BattleSchema::RaceSetup,0xd05f0e60b16b1b0aULL},
    {"4P_Broken_Lands","Разбитые миры",128,256,"K5Landing",BattleSchema::Tables,0x928ef1dca810c59eULL},
    {"8P_Kier_Harrad","Кир Харрад",256,256,"K5Landing",BattleSchema::Tables,0x47b9b417c6b017c5ULL},
    {"4P_Cape_of_Despair","Мыс Отчаяния",256,256,"K5Landing",BattleSchema::Tables,0x05f7de296370cf30ULL},
    {"Stronghold_Necron","Побережье Имосса",256,256,"termagant",BattleSchema::PlayerBase,0x5f38a6cbfa052181ULL},
    {"8P_Morholt_Range","Хребет Морхолт",256,256,"K5Landing",BattleSchema::Tables,0x0d53e49dea77c044ULL},
    {"Stronghold_Chaos_Marines","Полуостров Иселут",256,256,"hormagaunt",BattleSchema::PlayerBase,0x9d8378195c079824ULL},
    {"4P_Gurmuns_Pass","Перевал Гурмуна",128,128,"K5Landing",BattleSchema::Tables,0xe0c8fb063be2a835ULL},
    {"6P_Tristram_Plains","Поля Тристрам",256,128,"K5Landing",BattleSchema::Tables,0x86b1abfa02461ec6ULL},
    {"4P_Marconia","Маркония",256,256,"K5Landing",BattleSchema::Tables,0xb180221e459ac46bULL},
    {"6p_Parmenie","Пармениэ",128,128,"K5Landing",BattleSchema::Tables,0x796cfc2b973e9bebULL},
    {"6P_Parmenian_Heath","Парменийская степь",256,256,"K5Landing",BattleSchema::Tables,0x8c9e9ac28970c22fULL},
    {"Stronghold_Dark_Eldar","Лакунаэ",512,256,"termagant",BattleSchema::RaceSetup,0x4c64d3e667fa47a1ULL},
    {"4p_k5_cistern","Сердце улья",128,128,"K5Hive",BattleSchema::Tables,0xc2feb0e906643963ULL},
    {"4p_k5_terraces","Бассейн биомассы",128,128,"K5Delta",BattleSchema::Tables,0xb9bded04cae06355ULL},
    {"4p_k5_glasshouse","Споровые поля",128,128,"K5Delta",BattleSchema::Tables,0x67ef4e471b94637cULL},
    {"4p_k5_breakwater","Мёртвый город",128,128,"K5Port",BattleSchema::Tables,0xf47b2cd5c2d53b5cULL},
    {"4p_k5_masts","Заражённые пустоши",128,128,"K5Masts",BattleSchema::Tables,0x1f7715d4f2889c9fULL},
}};
inline bool sameName26(std::string_view name,std::string_view stem,bool local) {
    if(name==stem) return true;
    if(name.size()!=stem.size() || stem.substr(0,6)=="4p_k5_") return false;
    // Local SGA keys are lowercase. A save uses the exact .ter stem or the
    // observed uppercase form. No extensions, arbitrary case or paths.
    for(size_t i=0;i<name.size();++i) {
        char c=stem[i];
        if(local && c>='A' && c<='Z') c=char(c+32);
        if(!local && c>='a' && c<='z') c=char(c-32);
        if(name[i]!=c) return false;
    }
    return true;
}
inline uint32_t site26(std::string_view stem,bool local) {
    for(uint32_t i=0;i<fields26.size();++i)
        if(sameName26(stem,fields26[i].stem,local)) return i;
    return UINT32_MAX;
}
} // namespace vc::detail
