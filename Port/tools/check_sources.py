"""Verify the extracted Gamma source snapshot and its optional local build inputs."""
from pathlib import Path
import argparse, hashlib, subprocess, sys, json, os

base = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--workspace", type=Path, help="directory above source/ and build/ with private build inputs")
parser.add_argument("--sdk-tests",action="store_true",help="run synthetic mod tests with this Python")
parser.add_argument("--build-inputs", action="store_true",help="verify the local build tree while editing source files")
args=parser.parse_args()
if args.build_inputs and not args.workspace:parser.error("--build-inputs requires --workspace")
errors=[]
rows=(base/"SHA256SUMS.txt").read_text().splitlines()
for line in ([] if args.build_inputs else rows):
    digest,name=line.split("  ",1)
    target=(base/name).resolve()
    if not target.is_relative_to(base) or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
        errors.append("missing or changed: "+name)
if not args.build_inputs:print("Snapshot entries checked:",len(rows),flush=True)
if args.workspace:
    root=args.workspace.resolve()
    generated=root/"source/xexrecomp_port/generated/game"
    build=root/"build"
    for src in [root/"source/xexrecomp_port/src/common/game_info.cpp",
                build/"_deps/hulk_xex_sdk-src/runtime/app/main.cpp",
                build/"_deps/hulk_xex_sdk-src/runtime/core/input.cpp",
                build/"build.ninja",*(generated/f"ppc_recomp.{i}.cpp" for i in range(128)),
                *(build/f"_deps/ffmpeg-src/lib/{lib}.lib" for lib in ("avformat","avcodec","swscale","avutil"))]:
        if not src.is_file():errors.append("missing: "+str(src))
    try:
        plan=json.loads(subprocess.check_output(["ninja","-C",str(build),"-t","compdb","-x"]))
        outputs={p["output"] for p in plan}
        game={p for p in outputs if "HulkXexNative.dir/" in p and "/generated/game/ppc_recomp." in p and p.endswith(".cpp.obj")}
        if len(game)!=128 or "HulkXexNative.exe" not in outputs:
            errors.append("expected 128 generated compile jobs and the HulkXexNative.exe link target")
        objects=[item for item in game if (build/item).is_file()]
        if len(objects)!=128:errors.append("missing local object files")
        print("Generated Ninja jobs / objects:",len(game),len(objects))
    except (OSError,ValueError,subprocess.CalledProcessError) as err:
        errors.append(str(err))
if errors:
    for msg in errors[:20]:print(msg,file=sys.stderr)
    sys.exit(f"{len(errors)} problems")
if args.sdk_tests:
    subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","SDK","-p","test_*.py"],cwd=base,check=True)
    subprocess.run([sys.executable,"-B","examples/mod_roundtrip.py"],cwd=base,check=True)
print("Checks passed")
