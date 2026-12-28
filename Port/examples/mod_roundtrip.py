"""Create and validate a temporary mod using only synthetic data."""
from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"SDK"))
import gamma_mod as sdk

with tempfile.TemporaryDirectory() as tmp:
    mod=Path(tmp)/"Example"
    sdk.init(mod)
    sdk.check(mod)
    sdk.pack(mod)
    sdk.check(mod.with_suffix(".zip"))
print("Example mod and ZIP validated")
