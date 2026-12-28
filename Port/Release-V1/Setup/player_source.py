"""Verify the player artifact before packing GAMMA v1.0.0."""
from pathlib import Path
import json, os, hashlib
REQUIRED=('audio','audio_formats','memory','pool','graphics','formats','pointers','city',
          'doors','services','game_data','system','video','chime','fly','last','skyline','residency','page_access','city_cache','streets','vkpc','dx11','photo_backends','frame_rate','smooth','materials')

def verified_player():
    value=os.environ.get('GAMMA_PLAYER')
    if not value:
        raise RuntimeError('Set GAMMA_PLAYER to a verified release build of GammaBeta4.exe')
    p=Path(value).resolve(strict=True)
    if p.name.lower()!='gammabeta4.exe':
        raise ValueError('Build input must be GammaBeta4.exe')
    def data(name):return json.loads((p.parent/name).read_text(encoding='utf-8-sig'))
    config=data('features.json')
    blocked=('probe','replay','soldier','factory','frame_cost')
    if any(config.get(name) is not True for name in REQUIRED) or any(config.get(name) is not False for name in blocked):
        raise ValueError('Test replay, incomplete features or diagnostic build')
    linkage=data('pc_linkage.json')
    if (linkage['service_count']!=312 or linkage['abi'] or linkage['abi_sites'] or linkage['abi_units'] or
         len(linkage['slots'])!=312 or any(slot['abi_sites'] for slot in linkage['slots'])):
        raise ValueError('Incorrect service linkage')
    actual=hashlib.sha256(p.read_bytes()).hexdigest()
    if data('build.json')['sha256']!=actual:raise ValueError('Player changed after build')
    report=Path(__file__).resolve().parent/'QA'/f'REA-{actual[:12]}.json'
    pe=json.loads(report.read_text(encoding='utf-8-sig'))
    if pe['sha256']!=actual or pe['coverage']['status']!='complete' or pe['problems']:
        raise ValueError('Exact player needs a complete import review')
    return p
