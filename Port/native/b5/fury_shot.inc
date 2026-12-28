    // Automated footage only. The player's camera is untouched in a normal launch.
    if(qa && gamma_fury::shot.ready.load(std::memory_order_acquire)){
        auto& shot=gamma_fury::shot;
        static const float d=std::getenv("GAMMA_QA_DISTANCE")?float(std::atof(std::getenv("GAMMA_QA_DISTANCE"))):17.6f;
        static const float a=std::getenv("GAMMA_QA_ANGLE")?float(std::atof(std::getenv("GAMMA_QA_ANGLE"))):.45f;
        const float turn=shot.angle+a;
        const float x=std::sin(turn),z=std::cos(turn);
        const float pitch=.08f, cs=std::cos(pitch),sn=std::sin(pitch);
        desired=Pose{{shot.x+x*d,shot.y+4.4f-d*sn,shot.z+z*d},{z,0,-x},{x*sn,cs,z*sn},{-x*cs,sn,-z*cs}};
        return true;
    }
