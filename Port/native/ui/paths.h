#pragma once
#include "app/app.h"
#include "profiles.h"
#include <filesystem>
namespace gamma_paths {
namespace fs=std::filesystem;
inline const fs::path& directory(){ static const fs::path dir=app::ExeDir();return dir; }
inline bool installed(){ return directory().filename()==L"Direct" && directory().parent_path().filename()==L"Gamma"; }
inline fs::path home(){return installed()?directory().parent_path().parent_path():directory();}
inline fs::path profile(){return installed()?directory().parent_path()/L"settings.ini":directory()/L"Gamma.ini";}
inline fs::path assets(){return installed()?directory().parent_path()/L"Assets":directory()/L"GammaResources";}
inline fs::path saves(){return gamma_profiles::saves(gamma_profiles::active);}
inline fs::path title(){
    if(!installed())return directory()/L"assets";
    return home()/(std::getenv("GAMMA_ENGLISH")?L"TRG/Base/IncredibleHulk/games/incredible_hulk/game":L"RU_Game");
}
}
