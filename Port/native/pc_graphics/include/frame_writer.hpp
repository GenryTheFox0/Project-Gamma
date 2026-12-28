#pragma once
#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

namespace pc_graphics {
// Only plain owned CPU pixels are transferred. No mapped graphics pointers,
// device contexts or GPU object handles survive the submit call.
struct Frame {
    std::vector<std::uint8_t> bgra;
    unsigned width=0, height=0;
};
class FrameWriter {
    using Store=bool (*)(const unsigned char*,unsigned,unsigned);
    using Report=void (*)(bool);
    Store store_;
    Report report_;
    std::uint64_t budget_,pending_=0;
    std::size_t limit_,active_=0;
    std::deque<Frame> queue_;
    std::mutex guard_;
    std::condition_variable cv_;
    std::once_flag stop_;
    bool stopping_=false;
    std::thread worker_;
    void run() noexcept {
        for(;;){
            Frame f;
            {
                std::unique_lock lock(guard_);
                cv_.wait(lock,[&]{return stopping_||!queue_.empty();});
                if(queue_.empty())break;
                f=std::move(queue_.front());
                queue_.pop_front();
            }
            bool ok=false;
            try { ok=store_(f.bgra.data(),f.width,f.height); } catch(...) {}
            const auto used=f.bgra.capacity();
            std::vector<std::uint8_t>().swap(f.bgra);
            {
                std::lock_guard lock(guard_);
                pending_-=used;
                --active_;
            }
            if(report_)report_(ok);
        }
    }
public:
    FrameWriter(Store store,Report report,std::uint64_t budget=96u<<20,std::size_t limit=4)
        :store_(store),report_(report),budget_(budget),limit_(limit),worker_([this]{run();}){}
    FrameWriter(const FrameWriter&)=delete;
    FrameWriter& operator=(const FrameWriter&)=delete;
    ~FrameWriter(){close();}
    // A false return leaves ownership with the caller. Never block a render
    // thread to wait for the user to clear disk space or for an encoder.
    bool submit(std::vector<std::uint8_t>&& bgra,unsigned w,unsigned h) noexcept {
        if(!store_||!w||!h||w>16384||h>16384||std::uint64_t(w)*h*4!=bgra.size())return false;
        try{
            std::lock_guard lock(guard_);
            if(stopping_||active_>=limit_||bgra.capacity()>budget_-pending_)return false;
            auto& out=queue_.emplace_back();
            out.width=w;out.height=h;
            out.bgra=std::move(bgra);
            ++active_;pending_+=out.bgra.capacity();
            cv_.notify_one();
            return true;
        }catch(...){return false;}
    }
    void close() {
        std::call_once(stop_,[&]{
            {std::lock_guard lock(guard_);stopping_=true;}
            cv_.notify_all();
            if(worker_.joinable())worker_.join();
        });
    }
};
}
