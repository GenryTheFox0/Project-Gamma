"""Rebuild pipeline recipes from the player's own compiled shader caches, without adapter binaries or bytecode."""
import sys
from shader_catalog import NATIVE,pipelines,state_row
signatures={}
for tag in sys.argv[1:]:
    for state,vertex,pixel in pipelines(NATIVE.parent/'QA'/tag/'cache'):
        signatures[state]=(vertex,pixel)
lines=[state_row(vertex,pixel,state[16:]) for state,(vertex,pixel) in signatures.items()]
print('pipeline recipes',len(lines))
(NATIVE/'pipeline_list.inc').write_text('\n'.join(lines)+'\n')
