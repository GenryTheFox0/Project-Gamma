// Optional final display pass. Run before the display ramp and photo grading.
float3 GammaBright(float3 pixel) {
    float hi = max(max(pixel.r,pixel.g),pixel.b);
    return pixel*smoothstep(0.68,0.96,hi);
}
float3 GammaDisplayFX(float3 center, float2 texel, float2 size, float flags){
    float2 uv=texel/size, pixel=1.0/size;
    float bloom=fmod(flags,4.0);
    float sharp=fmod(floor(flags/4.0),4.0);
    float aa=fmod(floor(flags/16.0),4.0);
    float3 result=center;
    [branch] if(sharp+aa>0.0){
        float3 a=img.SampleLevel(ls,uv+float2(-pixel.x,0),0).rgb;
        float3 b=img.SampleLevel(ls,uv+float2(pixel.x,0),0).rgb;
        float3 d=img.SampleLevel(ls,uv+float2(0,-pixel.y),0).rgb;
        float3 e=img.SampleLevel(ls,uv+float2(0,pixel.y),0).rgb;
        float3 lo=min(center,min(min(a,b),min(d,e)));
        float3 hi=max(center,max(max(a,b),max(d,e)));
        const float3 lum=float3(0.299,0.587,0.114);
        float contrast=dot(hi-lo,lum);
        [branch] if(aa>0.0&&contrast>0.075){
            float2 g=float2(dot(a-b,lum),dot(d-e,lum));
            float2 dir=float2(-g.y,g.x)/max(0.02,max(abs(g.x),abs(g.y)));
            float2 slope=dir*pixel*0.68;
            float3 pair=0.5*(img.SampleLevel(ls,uv+slope,0).rgb+img.SampleLevel(ls,uv-slope,0).rgb);
            result=lerp(center,clamp(pair,lo,hi),aa*0.255*smoothstep(0.075,0.25,contrast));
        }
        float gain=0.28*sharp*(1.0-0.8*smoothstep(0.09,0.38,contrast));
        result=clamp(result+gain*(center-(a+b+d+e)*0.25),lo,hi);
    }
    [branch] if(bloom>0.0){
        float2 r=float2(1./size.x,1./size.y)*max(1.0,size.y/540.0);
        float3 glow=0;
        [unroll] for(int j=0;j<4;++j){
            float2 offset=float2(j<2?1.0:-1.0,(j==1||j==3)?1.0:-1.0);
            glow+=GammaBright(img.SampleLevel(ls,uv+offset*r*1.35,0).rgb);
            glow+=GammaBright(img.SampleLevel(ls,uv+float2(offset.x+offset.y,offset.y-offset.x)*r*1.9,0).rgb)*0.65;
        }
        result+=(1.0-saturate(result))*glow*(bloom*0.022);
    }
    return saturate(result);
}
