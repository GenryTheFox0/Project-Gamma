"""Build SM3 binding recipes from the measured title variants for a local test."""
from pathlib import Path
import csv
import json
import re


def emit(work):
    src = Path(__file__).resolve().parents[1]
    inputs = []
    for path in (src/'shader_list.inc', src/'next/street_shaders.inc'):
        inputs += [s for s in path.read_text().splitlines() if s.startswith('{')]
    descriptions = json.loads((work/'sm3-bindings.json').read_text())
    rows = list(csv.DictReader((work/'shaders.tsv').open(), delimiter='\t'))
    assert len(inputs) == len(rows) == len(descriptions)
    index = {}
    out = []
    for row, recipe in zip(rows,inputs):
        i = row['idx']
        meta = descriptions[i]
        key, hlsl, check = [int(x,16) for x in re.findall(r'0x([0-9a-fA-F]+)ull',recipe)]
        assert key == int(row['hash'],16) and hlsl == int(row['key'],16) and check == int(row['check'],16)
        index[hlsl,check] = int(i)
        options = [int(x) for x in re.findall(r'\{([0-9,]+)\}',recipe)[0].split(',')]
        assert len(options) == 84 and not options[82]
        options[83]=0
        pixel = meta['stage']=='ps'
        slots = [str(x) for x in meta['constants']]
        shapes = []
        for n,t in enumerate(meta['textures'].values()):
            assert t['swizzle']==[0,1,2,3]
            assert meta['registers'][f'pcTex{n}']==len(slots)+1+n
            assert meta['registers'][f'pcGamma{n}']==len(slots)+1+len(meta['textures'])+n
            shapes.append({'2D':'D3DRTYPE_TEXTURE','Cube':'D3DRTYPE_CUBETEXTURE'}[t['shape']])
        assert meta['registers']['pcDraw' if pixel else 'g_ndc_scale']==len(slots)
        path=work/'sm3_0'/f"{i}.{meta['stage']}.hlsl.cso"
        assert path.stat().st_size>8
        out.append(f"{{0x{key:016x}ull, {{{','.join(map(str,options))}}}, {int(pixel)}, {int(meta['vertex_bank'])}, "
                   f"{meta.get('fetches',0)}, {{{','.join(slots)}}}, {{{','.join(shapes)}}}}},")
    pairs=set()
    for path in (src/'pipeline_list.inc', src/'next/street_pipelines.inc'):
        for line in path.read_text().splitlines():
            if not line.startswith('{'): continue
            vs,vc,ps,pc=map(lambda x:int(x,16),re.findall(r'0x([\da-fA-F]+)ull',line)[:4])
            if (vs,vc) in index and (ps,pc) in index:
                pairs.add((index[vs,vc],index[ps,pc]))
    assert (13,14) in pairs
    (work/'legacy_pc9_recipes.inc').write_text('\n'.join(out)+'\n')
    (work/'legacy_pc9_pairs.inc').write_text(''.join(f'{{{v},{p}}},\n' for v,p in sorted(pairs)))
    print('SM3 verified records',len(rows),'unique linked pairs',len(pairs))


if __name__ == '__main__':
    import sys
    emit(Path(sys.argv[1]))
