    if((photo::Active()) && !lost_.load()){
        const HWND window=static_cast<HWND>(app::Window());
        audio::SetPaused(true);
        kernel::HoldGuestTime(true);
        while((photo::Active()) && !lost_.load() && IsWindow(window)){
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
            if(!(photo::Active()) || !IsWindow(window))break;
            if(IsIconic(window))continue;
            ResizeSwap();
            ShowFrame(t);
            ++frame_;
            Frame& held=CurrentFrame();
            WaitFence(held.fence);
            held.alloc->Reset();
            held.garbage.clear();
            RecycleLanes();
            Recycle(held.texels);
            if(FAILED(L().cl->Reset(held.alloc.Get(),nullptr))){lost_=true;NoRenderer();break;}
            Begin();
        }
        kernel::HoldGuestTime(false);
        audio::SetPaused(false);
        if(lost_.load() || !IsWindow(window))photo::Reset();
        fps_start_=std::chrono::steady_clock::now();fps_frames_=0;
    }