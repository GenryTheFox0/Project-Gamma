"""Index of a disc's data archives, for the checks that read the private game files."""
from pathlib import Path
import sys

CHECKOUT = Path(__file__).resolve().parents[3]
PLAY = CHECKOUT / 'Beta4/Play'
# The same data in the RU and USA editions.
DATA_PATHS = (PLAY / 'RU_Game/data/xenon', PLAY / 'TRG/Base/IncredibleHulk/games/incredible_hulk/game/data/xenon')
sys.path[:0] = [str(CHECKOUT / 'source/pc2008_mod/tools'), str(CHECKOUT / 'source/ci')]
from audit_hulk_pc_x360_ui_assets import parse_index


def read_index(folder):
    """Map each group and record hash to its offset, size and reserved word."""
    index = parse_index((folder / 'index.ind').read_bytes())
    assert index['endianness'] == 'big'
    return {group.lower(): {int(record['hash'], 16): (record['offset'], record['size'], record['reserved'])
                            for record in records} for group, records in index['groups'].items()}
