// Modify only the full-screen shadow visibility pass, before lighting, bloom and HUD.
// Keep all original bindings. t0 = scene depth, t1 = shadow atlas.
    if(stage==ShaderStage::Pixel && dwords==159 && Hash64(code,dwords*4)==0x81d56ffcbf2fbf90ull && (gamma_light::ao || gamma_light::shadow!=1)
       && program.find("float4 s2 = r[2].zzzz;")!=std::string::npos
       && program.find("oC[0].y = vt.y;")!=std::string::npos
       && program.find("float4 s1 = r[0].xzzz;")!=std::string::npos
       && program.find("t2.GetDimensions")!=std::string::npos){
        const std::string compare="float4 s1 = r[1];\n            float4 s2 = r[2].zzzz;\n            float4 vt = float4(s1 >= s2);";
        const std::string target="o.c0 = oC[0];";
        const auto shadow=program.find(compare);
        const auto apply=program.find(target);
        auto depth=program.find("float4 ft = t0.Sample");
        const auto entry=program.find("void Run(");
        if(shadow!=std::string::npos && apply!=std::string::npos && entry<depth && depth<shadow && shadow<apply){
            if(gamma_light::ao){
                const int taps=gamma_light::ao==1?3:(gamma_light::ao==2?5:8);
                std::string addition=R"AO(
    // Opposed samples cancel the first-order slope of a planar receiver.
    uint gw,gh;t0.GetDimensions(gw,gh);
    int2 dim=int2(gw,gh);
    int2 basePixel=clamp(int2(gammaDepthUV*float2(dim)),int2(0,0),dim-1);
    float z=t0.Load(int3(basePixel,0)).x;
    if(z>0.0 && z<0.99985 && gw>64 && gh>64) {
        float center=3.003/max(0.001,1.001-z);
        float radius=clamp(2.4*float(gh)/max(center,4.0),2.0,28.0);
        const float2 rays[8]={float2(1,0),float2(0,1),float2(.707,.707),float2(-.707,.707),
            float2(.924,.383),float2(.383,.924),float2(-.383,.924),float2(-.924,.383)};
        float occ=0;
        [unroll] for(int k=0;k<GTAPS;k++){
            int2 v=int2(round(rays[k]*radius*(.36+.19*float((k*3+1)%4))));
            float d1=t0.Load(int3(clamp(basePixel-v,int2(0,0),dim-1),0)).x;
            float d2=t0.Load(int3(clamp(basePixel+v,int2(0,0),dim-1),0)).x;
            float2 delta=center-3.003/max(0.001,1.001-float2(d1,d2));
            float2 falloff=1-smoothstep(float2(2.0,2.0),float2(10.0,10.0),abs(delta));
            float sense=max(.18,.0025*center);
            float2 side=clamp(delta/sense,-1.0,1.0)*falloff;
            occ+=saturate((side.x+side.y-.11)*.72);
        }
        o.c0.x*=1.0-0.44*occ/float(GTAPS);
    }
)AO";
                for(auto at=addition.find("GTAPS");at!=std::string::npos;at=addition.find("GTAPS"))
                    addition.replace(at,5,std::to_string(taps));
                program.insert(apply+target.size(),addition);
            }
            if(gamma_light::shadow==0){
                program.insert(shadow+compare.size(),"\n            vt=vt.xxxx;");
            }else if(gamma_light::shadow==2){
                program.insert(shadow+compare.size(),R"PCF(
            uint sw,sh;t1.GetDimensions(sw,sh);
            int2 tile=int2(sw,sh);
            int2 lightPixel=clamp(int2(r[2].xy*float2(tile)),int2(1,1),tile-2);
            float visibility=0;
            [unroll] for(int yy=-1;yy<=1;yy++){
                [unroll] for(int xx=-1;xx<=1;xx++){
                    float lightZ=t1.Load(int3(lightPixel+int2(xx,yy),0)).x;
                    visibility+=(lightZ>=s2.x?1.0:0.0)*float((2-abs(xx))*(2-abs(yy)));
                }
            }
            vt=lerp(vt,(visibility/16.0).xxxx,0.65);
)PCF");
            }
            if(gamma_light::ao){
                program.insert(depth,"gammaDepthUV=uv; ");
                program.insert(entry,"static float2 gammaDepthUV;\n");
            }
            LOGR("Beta5 shadow mask %016llx words=%zu filter=%d AO=%d",Hash64(code,dwords*4),dwords,gamma_light::shadow,gamma_light::ao);
        }
    }
