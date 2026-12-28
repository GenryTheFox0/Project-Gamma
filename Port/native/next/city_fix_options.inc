// Distances are in the game's own units. Detail and haze are percentages.
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
namespace gamma_city {
using Options=std::array<int,5>;
inline constexpr Options original={2000,50,100,100,100};
inline constexpr Options desktop={3000,100,150,150,120};
inline constexpr Options maximum={6000,300,250,250,160};
inline constexpr Options steps={1000,50,25,25,10};
inline constexpr int firstKey=11;

inline bool valid(const Options& v) {
    for(size_t i=0;i<v.size();++i)
        if(v[i]<original[i]||v[i]>maximum[i]||(v[i]-original[i])%steps[i])return false;
    return true;
}
inline Options loaded=original; // initialized by gamma_menu::Init before any title thread
inline std::atomic<int> fog{100}; // live change in the temporary distance vector
inline bool diagnostics=false;
inline std::atomic<unsigned> witnesses{0};
constexpr unsigned levelSource=1,blockSource=2,skySource=4;
Options selected();
bool restore(bool stock);
bool pending();
}
