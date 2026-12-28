from pathlib import Path
here=Path(__file__).parent
def outputs(d12,client,audio,one):
    # The existing setting is an integer percent. Use the exact 480/720
    # value for 480p rather than allocating a 483-line target.
    d12=d12.replace('app::RenderScale(guest_h_)','GammaPCScale(guest_h_)')
    where='bool D3D12Backend::Init(uint32_t width, uint32_t height) {'
    d12=one(d12,where,'''static float GammaPCScale(uint32_t height){
    const auto& cfg=app::Get();
    if(height && cfg.height==720 && cfg.render_percent==67) return 480.f/float(height);
    return app::RenderScale(height);
}
'''+where)
    where='Variant* D3D12Backend::FindVariant(Shader* s, const ShaderOptions& opt) {'
    d12=one(d12,where,(here/'fast_shader.inc').read_text()+'\n'+where)
    d12=one(d12,'    v->opt = opt;', '''    v->opt = opt;
    if(GammaUseProgram(*s,opt,*v)){
        ++g_perf.shaders;
        return v.get();
    }''')
    audio=one(audio,'namespace audio {',(here/'mix.h').read_text().replace('#pragma once','')+'\nnamespace audio {')
    audio=one(audio,'    uint32_t next = 0;','''    uint32_t next = 0;
    gamma_audio::Headroom headroom;
    std::vector<float> output_matrix;''')
    audio=one(audio,'    d.voice->SetOutputMatrix(d.master, kChannels, outputs, m.data());','''    if(SUCCEEDED(d.voice->SetOutputMatrix(d.master, kChannels, outputs, m.data())))
        d.output_matrix=std::move(m);''')
    audio=one(audio,'    std::memcpy(slot, samples, frames * kChannels * sizeof(float));','''    std::memcpy(slot, samples, frames * kChannels * sizeof(float));
    const auto& m=g_device->output_matrix;
    g_device->headroom.process(slot,frames,m.data(),uint32_t(m.size()/kChannels));''')
    client=one(client,'constexpr uint32_t kQueue = 4;','constexpr uint32_t kQueue = 6;')
    return d12,client,audio
