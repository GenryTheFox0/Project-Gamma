// AMD FidelityFX FSR 1, EASU pass (MIT, see licenses). An edge-directed Lanczos filter over 12 source texels.
//     b c
//   e f g h
//   i j k l
//     n o
float GammaLuma(float3 c){return c.g+0.5*(c.r+c.b);}
void GammaEdge(inout float2 dir,inout float len,float w,float a,float b,float c,float d,float e){
    float2 d2=float2(d-b,e-a);
    float2 l=float2(max(abs(d-c),abs(c-b)),max(abs(e-c),abs(c-a)));
    l=saturate(abs(d2)/max(l,1e-5));
    dir+=d2*w;
    len+=dot(l*l,w.xx);
}
void GammaTap(inout float3 sum,inout float total,float2 off,float2 dir,float2 len,float lob,float clip,float3 c){
    float2 v=float2(dot(off,dir),dot(off,float2(-dir.y,dir.x)))*len;
    float d2=min(dot(v,v),clip);
    float base=0.4*d2-1.0,window=lob*d2-1.0;
    float w=(1.5625*base*base-0.5625)*window*window;
    sum+=c*w;total+=w;
}
float3 GammaUpscale(float2 texel,float2 size){
    float2 at=texel-0.5,p=frac(at);
    int2 o=int2(floor(at)),last=int2(size)-1;
#define GAMMA_TEXEL(x,y) img.Load(int3(clamp(o+int2(x,y),0,last),0)).rgb
    float3 b=GAMMA_TEXEL(0,-1),c=GAMMA_TEXEL(1,-1);
    float3 e=GAMMA_TEXEL(-1,0),f=GAMMA_TEXEL(0,0),g=GAMMA_TEXEL(1,0),h=GAMMA_TEXEL(2,0);
    float3 i=GAMMA_TEXEL(-1,1),j=GAMMA_TEXEL(0,1),k=GAMMA_TEXEL(1,1),l=GAMMA_TEXEL(2,1);
    float3 n=GAMMA_TEXEL(0,2),q=GAMMA_TEXEL(1,2);
#undef GAMMA_TEXEL
    float lb=GammaLuma(b),lc=GammaLuma(c),le=GammaLuma(e),lf=GammaLuma(f),lg=GammaLuma(g),lh=GammaLuma(h);
    float li=GammaLuma(i),lj=GammaLuma(j),lk=GammaLuma(k),ll=GammaLuma(l),ln=GammaLuma(n),lq=GammaLuma(q);
    float2 dir=0;float len=0;
    GammaEdge(dir,len,(1-p.x)*(1-p.y),lb,le,lf,lg,lj);
    GammaEdge(dir,len,p.x*(1-p.y),lc,lf,lg,lh,lk);
    GammaEdge(dir,len,(1-p.x)*p.y,lf,li,lj,lk,ln);
    GammaEdge(dir,len,p.x*p.y,lg,lj,lk,ll,lq);
    float strength=dot(dir,dir);
    dir=strength<1.0/32768.0?float2(1,0):dir/sqrt(max(strength,1e-9));
    len*=0.5;len*=len;
    float stretch=1.0/max(abs(dir.x),abs(dir.y));
    float2 scale=float2(1.0+(stretch-1.0)*len,1.0-0.5*len);
    float lob=0.5-0.29*len,clip=1.0/lob;
    float3 sum=0;float total=0;
    GammaTap(sum,total,float2(0,-1)-p,dir,scale,lob,clip,b);
    GammaTap(sum,total,float2(1,-1)-p,dir,scale,lob,clip,c);
    GammaTap(sum,total,float2(-1,1)-p,dir,scale,lob,clip,i);
    GammaTap(sum,total,float2(0,1)-p,dir,scale,lob,clip,j);
    GammaTap(sum,total,float2(0,0)-p,dir,scale,lob,clip,f);
    GammaTap(sum,total,float2(-1,0)-p,dir,scale,lob,clip,e);
    GammaTap(sum,total,float2(1,1)-p,dir,scale,lob,clip,k);
    GammaTap(sum,total,float2(2,1)-p,dir,scale,lob,clip,l);
    GammaTap(sum,total,float2(2,0)-p,dir,scale,lob,clip,h);
    GammaTap(sum,total,float2(1,0)-p,dir,scale,lob,clip,g);
    GammaTap(sum,total,float2(1,2)-p,dir,scale,lob,clip,q);
    GammaTap(sum,total,float2(0,2)-p,dir,scale,lob,clip,n);
    return clamp(sum/total,min(min(f,g),min(j,k)),max(max(f,g),max(j,k)));
}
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
