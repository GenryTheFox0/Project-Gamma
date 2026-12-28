    if (std::getenv("GAMMA_QA_MUTE") && std::getenv("GAMMA_QA_TIMES")) {
        using Clock=std::chrono::steady_clock;
        static auto start=Clock::now(), previous=start;
        static FILE* frames=std::fopen("times.csv","w");
        auto now=Clock::now();
        if(frames) {
            std::fprintf(frames,"%llu,%.4f,%.4f\n",static_cast<unsigned long long>(presents_),
                std::chrono::duration<double>(now-start).count(),
                std::chrono::duration<double,std::milli>(now-previous).count());
            if(presents_%60==0)std::fflush(frames);
        }
        previous=now;
    }
