"""SM3 stage lowering for the tested Xbox material variants.

Vertex inputs are decoded float4 stream elements in fetch order (TEXCOORD0
up), plus an explicit float vertex index in TEXCOORD9. Relative vertex
constants use point sampling of a 256x1 A32B32G32R32F vertex texture.
A host adapter must supply the packed constant map and texture descriptors.
Only draws with no user clip planes are accepted by this test dialect.
"""
from pathlib import Path
import csv
import json
import re


def lower(src, stage, swizzles=None):
    pixel = stage == 'ps'
    run = src[src.index('void Run()'):src.index('struct PIn' if pixel else 'struct VOut')]
    definitions = src[src.index('static float4 r[64]'):src.index('bool BoolConst')]
    math = src[src.index('// the console'):src.index('static float4 oC[4]' if pixel else 'cbuffer Fetch')]
    helpers = src[src.index('static bool pn;'):src.index('float Kill(' if pixel else 'void Run()')]
    if not pixel and 'discard' in helpers:
        helpers = helpers[:helpers.index('float Kill(')]
    math = math.replace('switch (uint(c.z))', 'switch (int(c.z))')
    prefix = '#define select(c,a,b) ((c)?(a):(b))\n#define or(a,b) ((a)||(b))\n'
    prefix += definitions + math + helpers
    constants = sorted({int(x) for x in re.findall(r'\bc\[(\d+)\]', run)})
    mapping = {'stage': stage, 'registers': {}, 'constants': {}, 'textures': {}, 'vertex_bank': False}
    slot = 0

    def uniform(name):
        nonlocal prefix, slot
        mapping['registers'][name] = slot
        prefix += f'float4 {name} : register(c{slot});\n'
        slot += 1

    for c in constants:
        mapping['constants'][c] = slot
        uniform(f'xc{c}')
        run = run.replace(f'c[{c}]', f'xc{c}')
    if pixel:
        uniform('pcDraw')
        prefix += 'static float4 oC[4];\nstatic float oDepth;\n'
        # Gamma is a component operation after filtering and swizzle. The
        # D3D9 sRGB sampler would apply a different curve before filtering.
        prefix += """
float4 PcPwl(float4 ft, float4 mask) {
    [branch] if (any(mask)) {
        float4 u = saturate(ft) * 255.0;
        float4 a = step(64.0,u), b = step(96.0,u), d = step(192.0,u);
        float4 slope = 1.0+a+2.0*b+4.0*d;
        float4 x = u*slope - (64.0*a+192.0*b+768.0*d);
        float4 linearColor = (x+floor(x*slope*(1.0/1024.0)))*(1.0/1023.0);
        ft = lerp(ft,linearColor,mask);
    }
    return ft;
}
"""
        prefix += 'float Kill(bool c) { if(c) discard; return c ? 1 : 0; }\n'
        prefix += '#define g_alpha_func pcDraw.x\n#define g_alpha_ref pcDraw.y\n#define g_vpos_scale pcDraw.z\n#define g_input_shift pcDraw.w\n'
        if 'static float2 g_pixel;' in src:
            start = src.index('static float2 g_pixel;')
            prefix += src[start:src.index('}',start)+1] + '\n' if 'float2 PointTexel(' in src else 'static float2 g_pixel;\n'
        for shape, which in re.findall(r'Texture(\w+)<float4> t(\d+) : register',src):
            if shape not in ('2D', 'Cube'):
                raise ValueError(f'Unsupported sampler {shape}')
            t = int(which)
            prefix += f'sampler{shape.upper()} ts{t} : register(s{t});\n'
            uniform(f'pcTex{t}')
            swizzle = swizzles[t] if swizzles else (0,1,2,3)
            mapping['textures'][t] = dict(shape=shape, swizzle=swizzle)
            run = run.replace(f't{t}.GetDimensions(size.x, size.y);', f'size = pcTex{t}.xy;')
            run = run.replace(f'(g_resolved_ps >> {t} & 1) ? g_resolve_shift : 0', f'pcTex{t}.z')
            run = run.replace(f'(g_point_ps >> {t} & 1)', f'(pcTex{t}.w != 0)')
            run = run.replace(f't{t}.Sample(s{t}, ', f'tex{shape.upper()}(ts{t}, ')
            values = ','.join(('ft.x','ft.y','ft.z','ft.w','0.0','1.0')[x] for x in swizzle)
            run = run.replace(f'Swizzled(ft, {t})', f'PcPwl(float4({values}),pcGamma{t})')
        for t in mapping['textures']:
            uniform(f'pcGamma{t}')
        if any(tag in run for tag in ('GetDimensions', '.Sample', 'Swizzled', '>>', '<<')):
            raise ValueError('Unconverted legacy texture operation')
        suffix = src[src.index('struct PIn'):]
        suffix = (suffix.replace('float4 pos : SV_Position;', 'float2 pos : VPOS;')
                  .replace('bool front : SV_IsFrontFace;', 'float front : VFACE;')
                  .replace('i.front ?', 'i.front > 0 ?').replace('SV_Target','COLOR').replace('SV_Depth','DEPTH')
                  .replace('v[16]', 'v[9]').replace('k < 16;', 'k < 9;').replace('uint k', 'int k')
                  .replace('switch (g_alpha_func)', 'switch (int(g_alpha_func))'))
    else:
        uniform('g_ndc_scale')
        uniform('g_ndc_offset')
        uniform('pcFlags')
        prefix += 'static float4 o_pos;\nstatic float4 o[16];\n'
        if re.search(r'\bc\[\(', run):
            prefix += 'sampler2D vbank : register(s0);\n'
            prefix += 'float4 vcRel(int i){return tex2Dlod(vbank,float4(frac((float(i)+0.5)/256.0),0.5,0,0));}\n'
            mapping['vertex_bank'] = True
            run = re.sub(r'\bc\[\((\d+) \+ a0\) & 255\]',r'vcRel(\1 + a0)',run)
        fetches = sorted({int(k) for k in re.findall(r'VertexFetch\((\d+), r\[0\]\.x\)',run)})
        assert fetches == list(range(len(fetches))) and len(fetches) <= 9
        mapping['fetches'] = len(fetches)
        prefix += 'struct VIn {\n' + ''.join(f' float4 f{k}:TEXCOORD{k};\n' for k in fetches)
        prefix += ' float id:TEXCOORD9;\n};\n'
        run = run.replace('void Run()', 'void Run(VIn vin)')
        run = re.sub(r'VertexFetch\((\d+), r\[0\]\.x\)', r'vin.f\1', run)
        if 'VertexFetch' in run or re.search(r'\bc\[',run):
            raise ValueError('Unconverted legacy vertex operation')
        suffix = """struct VOut { float4 pos : POSITION; float4 o[9] : TEXCOORD0; };
VOut main(VIn vin) {
    r[0].x = vin.id; Run(vin);
    float4 pos = o_pos;
    if (pcFlags.z == 0) pos.w = 1 / pos.w;
    if (pcFlags.x != 0 && (pos.w == 0 || !isfinite(pos.w))) pos.w = 1;
    if (pcFlags.x != 0) pos.xy *= pos.w;
    if (pcFlags.y != 0) pos.z *= pos.w;
    pos.xyz = pos.xyz * g_ndc_scale.xyz + g_ndc_offset.xyz * pos.w;
    pos.z = pos.w - pos.z;
    VOut v; v.pos = pos;
    [unroll] for (int j=0; j<9; ++j) v.o[j] = o[j];
    return v;
}
"""
    assert slot <= (224 if pixel else 256)
    out = (prefix + run + suffix).replace('ddx_fine(', 'ddx(').replace('ddy_fine(', 'ddy(')
    return out, mapping


def convert(work):
    folder=work/'sm3'
    folder.mkdir(exist_ok=True)
    records = {}
    for rec in csv.DictReader((work/'shaders.tsv').open(), delimiter='\t'):
        name=rec['idx']+'.'+rec['stage']+'.hlsl'
        if any(int(rec[k]) for k in ('unknown','memexport','anywhere')):
            raise ValueError(f'Unsupported shader {name}')
        out, meta = lower((work/'hlsl'/name).read_text(),rec['stage'])
        (folder/name).write_text(out, encoding='utf-8')
        records[rec['idx']] = meta
    (work/'sm3-bindings.json').write_text(json.dumps(records,indent=2))
    print('SM3 stage candidates',len(records))


if __name__ == '__main__':
    import sys
    convert(Path(sys.argv[1]))
