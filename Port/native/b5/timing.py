def adapt(jobs,here,text,one):
    # The simulation constructor, fixed-step accumulator and iteration cap
    # are in the same GameStop unit. Keep the 50 ms maximum catch-up budget.
    src=jobs['ppc40']
    src=one(src,'\t// 82611614 stfs f0, 20(r31)\n\tppc_stf32(PPC_DISP(r31, 20), f0);',
        '''\t// Store a consistent, fixed interval for this world's entire lifetime.
    f0=gamma_sim::interval(f0);
    ppc_stf32(PPC_DISP(r31, 20), f0);''')
    src=one(src,'\t// 826118A4 addi r11, r0, 3\n\tr11 = 0x3ull;',
        '\tr11 = gamma_sim::budget(f0);')
    src=one(src,'\t// 826118DC cmpi cr6, r11, 3\n\tcr6 = ppc_cmps(int32_t(r11), 3, xer_so);',
        '\tcr6 = ppc_cmps(int32_t(r11), gamma_sim::budget(f0), xer_so);')
    src=one(src,'\t// 82611938 lfs f1, 20(r31)\n\tf1 = ppc_ldf32(PPC_DISP(r31, 20));',
        '\tf1 = ppc_ldf32(PPC_DISP(r31, 20));\n\tgamma_sim::sample(f1);')
    jobs['ppc40']='namespace gamma_sim { double interval(double); int budget(double); void sample(double); }\n'+src
    host=jobs['+pc_host']
    host=one(host,'    gamma_light::shadow=get(L"ShadowQuality",1,0,2);','''    gamma_sim::fast=get(L"Physics120",0)!=0;
    gamma_light::shadow=get(L"ShadowQuality",1,0,2);''')
    host=one(host,'namespace gamma_pc {\nnamespace {',text(here/'b5/timing.inc')+'\nnamespace gamma_pc {\nnamespace {')
    jobs['+pc_host']=host
