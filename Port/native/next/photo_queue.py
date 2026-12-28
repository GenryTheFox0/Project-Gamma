"""Copy from GPU in the owning API and encode on a bounded CPU queue."""
def adapt(here,jobs,source,put,one):
    proto='''
#include <vector>
#include <cstdint>
namespace photo {bool Queue(std::vector<std::uint8_t>&&,unsigned,unsigned) noexcept;}
'''
    s=source(here/'pc_graphics/include/frame_writer.hpp').removeprefix('#pragma once\n')
    s+='\n'+source(jobs['+screenshot'])+'''
namespace photo {
namespace {
std::mutex exportLock;
pc_graphics::FrameWriter* exports=nullptr;
bool closing=false;
}
bool Queue(std::vector<std::uint8_t>&& pixels,unsigned w,unsigned h) noexcept{
    try{
        std::lock_guard lock(exportLock);
        if(closing)return false;
        if(!exports)exports=new pc_graphics::FrameWriter(Store,Saved);
        return exports->submit(std::move(pixels),w,h);
    }catch(...){return false;}
}
void FlushGraphicsExports(){
    pc_graphics::FrameWriter* p;
    {std::lock_guard lock(exportLock);closing=true;p=exports;exports=nullptr;}
    if(p){p->close();delete p;}
}
}
'''
    jobs['+screenshot']=put('photo_queue.cpp',s)
    boot=one(source(jobs['kernel/boot']),'    LOGR("Exit (%d)", code);','    photo::FlushGraphicsExports();\n    LOGR("Exit (%d)", code);')
    jobs['kernel/boot']=put('photo_queue_boot.cpp','namespace photo {void FlushGraphicsExports();}\n'+boot)
    d=one(source(jobs['gpu/d3d12']),'saved=photo::Store(pixels.data(),w,h);','saved=photo::Queue(std::move(pixels),w,h);')
    d=one(d,'        photo::Saved(saved);','        if(!saved)photo::Saved(false);')
    jobs['gpu/d3d12']=put('photo_queue_d12.cpp',proto+d)
    if 'gpu/d3d11' in jobs:
        s=one(source(jobs['gpu/d3d11']),'if(toPhoto)return photo::Store(pixels.data(),w,h);','if(toPhoto)return photo::Queue(std::move(pixels),w,h);')
        s=one(s,'if(photo::Take())photo::Saved(ReadSwap(true));','if(photo::Take()&&!ReadSwap(true))photo::Saved(false);')
        jobs['gpu/d3d11']=put('photo_queue_d11.cpp',proto+s)
    if 'gpu/vulkan' in jobs:
        v=one(source(jobs['gpu/vulkan']),'if(shoot)saved=photo::Store(bgra.data(),bb.w,bb.h);',
              'if(shoot)saved=photo::Queue(std::move(bgra),bb.w,bb.h);')
        v=one(v,'if(shoot)photo::Saved(saved);','if(shoot&&!saved)photo::Saved(false);')
        jobs['gpu/vulkan']=put('photo_queue_vk.cpp',proto+v)
