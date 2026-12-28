"""Build the offline data preparation helper, never linked into the PC player."""
import subprocess as sp
from pathlib import Path
here=Path(__file__).parent.parent.resolve()
build=here.parents[1]/'build'
sdk=build/'_deps/hulk_xex_sdk-src/runtime'
objs=build/'CMakeFiles/HulkXexNative.dir/_deps/hulk_xex_sdk-src/runtime'
out=here/'out'
def generate():
    data=(here/'pcdata.inc').read_text(encoding="utf-8")
    sig=(here/'pcdata.sha256').read_text().strip()
    if len(sig)!=64:raise RuntimeError('No verified PC pack digest')
    const=data[data.index('namespace gamma_data {'):data.index('static bool mounted=')]
    body=data[data.index('std::string hash('):data.index('bool importTitle(')]
    return ('''#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <filesystem>
#include <fstream>
#include <cstring>
#include <algorithm>
#include <array>
#include "branch.h"
'''+const+body+'''int prepare(const fs::path& input,const fs::path& output){
    std::ifstream f(input,std::ios::binary|std::ios::ate);
    if(!f||f.tellg()!=17055744)return 2;
    Bytes raw(17055744);f.seekg(0);
    if(!f.read((char*)raw.data(),raw.size())||
       hash(raw)!="346a73690303f6633bfdaf9850e78793fe07cdbfb8f849b89fbee320630b11f0")return 3;
    xex::Image image;std::string error;Bytes blob;
    if(!image.Load(raw,error)||!encode(image,blob)||hash(blob)!=expected)return 4;
    if(output.filename()==L"catalogue.xdbf"){
        if(image.resources.size()!=1)return 10;
        const auto& content=image.resources.front();
        if(content.name!="534507F1" || !image.Contains(content.va,content.size) || content.size!=547622)return 11;
        blob.assign(image.Ptr(content.va),image.Ptr(content.va)+content.size);
    }
    HANDLE h=CreateFileW(output.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(h==INVALID_HANDLE_VALUE)return 5;
    DWORD wrote=0;
    bool ok=WriteFile(h,blob.data(),DWORD(blob.size()),&wrote,nullptr)&&wrote==blob.size()&&FlushFileBuffers(h);
    CloseHandle(h);return ok?0:6;
}
}
int wmain(int argc,wchar_t**argv){
    try{return argc==3?gamma_data::prepare(argv[1],argv[2]):1;}catch(...){return 9;}
}
''').replace('GAMMA_PACKAGE_DIGEST',sig)
def compile():
    source=out/'ReadAwards.cpp'
    source.write_text(generate(),encoding='utf-8')
    args=['clang++.exe','-std=c++20','-O2','-fuse-ld=lld','-D_DLL','-D_MT','-Xclang','--dependent-lib=msvcrt',
          '-I',str(sdk),'-I',str(here/'base'),'-I',str(here),str(source),
          str(objs/'xex/xex.cpp.obj'),str(objs/'xex/lzx.cpp.obj'),'-lbcrypt','-o',str(out/'ReadAwards.exe')]
    sp.run(args,cwd=out,check=True)
if __name__=='__main__':compile()
