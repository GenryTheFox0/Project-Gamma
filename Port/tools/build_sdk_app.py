"""Build Gamma SDK.exe, its Runtime folder and the licences of the bundled libraries from Port/SDK.

  python tools/build_sdk_app.py --icon Gamma.ico --output <folder>

Needs the packages in tools/sdk-requirements.txt. The output folder holds the files as setup installs them.
"""
from importlib import metadata
from pathlib import Path
import argparse, os, shutil, subprocess, sys

PORT = Path(__file__).resolve().parents[1]
LIBRARIES = ("numpy", "Pillow", "pyinstaller")


def build_app(icon, output):
    work = output / "work"
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(work / "config"), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--windowed", "--name", "Gamma SDK", "--contents-directory", "Runtime",
                    "--icon", str(icon), "--paths", str(PORT / "SDK"), "--exclude-module", "yaml",
                    "--distpath", str(work / "dist"), "--workpath", str(work / "build"), "--specpath", str(work),
                    str(PORT / "SDK/gamma_studio.py")], env=env, check=True)
    shutil.move(work / "dist/Gamma SDK", output / "SDK")


def copy_licences(target):
    target.mkdir(parents=True)
    for name in LIBRARIES:
        files = [f for f in metadata.files(name) or () if ".dist-info" in f.parts[0]
                 and f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
        if not files:
            raise SystemExit(f"{name} has no licence file.")
        for number, file in enumerate(sorted(files)):
            shutil.copyfile(file.locate(), target / f"{name}{number}.txt")
    python = Path(sys.base_prefix)
    shutil.copyfile(python / "LICENSE.txt", target / "Python.txt")
    terms = sorted((python / "tcl").glob("tk*/license.terms"))
    if not terms:
        raise SystemExit("The Tk licence is missing from this Python installation.")
    shutil.copyfile(terms[-1], target / "Tk.txt")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--icon", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="a folder that this script replaces")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        if not (output / "sdk-app.txt").is_file():
            raise SystemExit(f"{output} was not made by this script. Choose another folder.")
        shutil.rmtree(output)
    output.mkdir(parents=True)
    (output / "sdk-app.txt").write_text("Made by tools/build_sdk_app.py.\n", encoding="ascii")
    build_app(args.icon.resolve(), output)
    copy_licences(output / "licenses/SDK")
    print("Built", output / "SDK/Gamma SDK.exe", "with Python", sys.version.split()[0])


if __name__ == "__main__":
    main()
