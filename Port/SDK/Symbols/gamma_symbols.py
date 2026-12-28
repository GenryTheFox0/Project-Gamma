"""Local GAMMA SDK index. No game code, binaries, or remote services required."""
import argparse
import collections
import csv
import io
import os
from pathlib import Path
import re
import struct
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
FIELDS = ("ppc", "rva", "names", "status", "size", "description", "evidence",
          "source_file", "draft_percent", "missing_values")


def sdk_map(path):
    data = path.read_bytes()
    if data[:5] != b"GADR2" or len(data) < 13 or (len(data)-5) % 8:
        raise ValueError(f"{path}: expected GADR2 + <PPC, RVA> pairs")
    mapping = dict(struct.iter_unpack("<II", data[5:]))
    if len(mapping) != (len(data)-5)//8:
        raise ValueError("Duplicate guest addresses in addresses.bin")
    return mapping


def records(archive, suffix, required):
    names = [name for name in archive.namelist()
             if name == suffix or name.endswith("/" + suffix)]
    if len(names) != 1 or archive.getinfo(names[0]).file_size > 64*1024*1024:
        raise ValueError(f"Expected one {suffix} smaller than 64 MiB")
    with archive.open(names[0]) as source, io.TextIOWrapper(source, encoding="utf-8-sig", newline="") as text:
        rows = csv.DictReader(text, delimiter="\t", quoting=csv.QUOTE_NONE)
        if not set(required.split()).issubset(rows.fieldnames or ()):
            raise ValueError(f"Incompatible columns in {suffix}")
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Malformed {suffix} line {rows.line_num}")
            yield row


def address(number):
    return "" if number is None else f"0x{number:08X}"


def export(args, mapping):
    if args.tsv.suffix.lower() != ".tsv":
        raise ValueError("Choose a .tsv output file")
    output = args.tsv.resolve()
    if output in (args.sdk.resolve(), args.zip.resolve()):
        raise ValueError("Output must be separate from both inputs")
    if output.exists() and not args.replace:
        raise ValueError(f"{output.name} exists. Use --replace for an intentional update")
    labels = collections.defaultdict(list)
    evidence = collections.defaultdict(list)
    notes = collections.defaultdict(list)
    counts = collections.Counter()
    temporary = None
    try:
        with zipfile.ZipFile(args.zip) as z, tempfile.NamedTemporaryFile(
                dir=output.parent, suffix=".tmp", delete=False, mode="w", encoding="utf-8-sig", newline="") as out:
            temporary = Path(out.name)
            for rec in records(z, "names/function_names.tsv", "address name evidence"):
                key = int(rec["address"], 16)
                labels[key].append(rec["name"])
                evidence[key].append(rec["evidence"])
            for rec in records(z, "missing_values.tsv", "function call_address register problem"):
                notes[rec["function"]].append(f'{rec["call_address"]} {rec["register"]} {rec["problem"]}')
            writer = csv.writer(out, delimiter="\t", lineterminator="\n")
            writer.writerow(FIELDS)
            for rec in records(z, "functions.tsv", "function address size status file game_name description draft_similarity_percent"):
                if not args.all and rec["status"] in ("library", "jump stub"):
                    continue
                key = int(rec["address"], 16)
                rva = mapping.get(key)
                names = [rec["game_name"], *labels.get(key, ())]
                names = " | ".join(dict.fromkeys(filter(None, names)))
                issues = notes.get(rec["function"], ())
                writer.writerow((address(key), address(rva), names, rec["status"], rec["size"],
                                 rec["description"], " | ".join(dict.fromkeys(evidence.get(key, ()))),
                                 rec["file"], rec["draft_similarity_percent"], " | ".join(issues)))
                counts["rows"] += 1
                counts["with_rva"] += rva is not None
                counts["named"] += bool(names)
                counts["named_with_rva"] += bool(names) and rva is not None
                counts["matched"] += rec["status"].startswith("matched")
                counts["warnings"] += bool(issues)
        os.replace(temporary, output)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    print(output)
    print("  ".join(f"{key}={value}" for key, value in counts.items()))
    print("RVA means the SDK has an entry at this PPC address. Verify the game version separately.")


def find(args, mapping):
    query = args.query.strip().casefold()
    if not query or args.limit < 1:
        raise ValueError("Enter a nonempty query and a positive limit")
    is_rva = query.startswith("rva:")
    needle = query.removeprefix("rva:").removeprefix("fn_")
    numeric = is_rva or re.fullmatch(r"(?:0x)?[0-9a-f]{8}", needle)
    target = int(needle, 16) if numeric else None
    count = 0
    with args.tsv.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, delimiter="\t")
        if tuple(rows.fieldnames or ()) != FIELDS:
            raise ValueError("Not a GAMMA symbol index. Run export first")
        for rec in rows:
            if not numeric and query not in rec["names"].casefold() and query not in rec["description"].casefold():
                continue
            ppc = int(rec["ppc"], 16)
            rva = mapping.get(ppc)
            if numeric and target != (rva if is_rva else ppc):
                continue
            if count == args.limit:
                print("More hits available. Increase --limit")
                break
            count += 1
            print(f'{rec["ppc"]}  RVA {address(rva) or "-"}  {rec["status"]}  {rec["names"] or "(unnamed)"}')
            if rec["rva"] != address(rva):
                print("  SDK changed. Showing current RVA. Refresh the TSV with export --replace")
            for key in ("description", "source_file", "missing_values"):
                if rec[key]:
                    print(f"  {key}  {rec[key]}")
    if not count:
        print("No matching rows")
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description="GAMMA SDK | lookup by guest PPC address, PC RVA, name or description")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--sdk", type=Path, default=HERE.parent / "addresses.bin", help="GADR2 file (default ../addresses.bin relative to this script)")
    shared.add_argument("--tsv", type=Path, default=HERE / "symbols.tsv", help="index path (default alongside script)")
    sub = parser.add_subparsers(dest="action", required=True)
    exp = sub.add_parser("export", parents=[shared], help="read only annotation tables from a local decomp ZIP")
    exp.add_argument("zip", type=Path)
    exp.add_argument("--all", action="store_true", help="include libraries and jump stubs")
    exp.add_argument("--replace", action="store_true", help="overwrite an existing output index")
    lookup = sub.add_parser("find", parents=[shared], help="query the local index using the current SDK map")
    lookup.add_argument("query", help="name, text, 821D0770, fn_821D0770 or rva:002EFBD0")
    lookup.add_argument("--limit", type=int, default=12)
    args = parser.parse_args()
    try:
        mapping = sdk_map(args.sdk)
        if args.action == "export":
            export(args, mapping)
            return 0
        return find(args, mapping)
    except (OSError, ValueError, zipfile.BadZipFile, csv.Error, RuntimeError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    raise SystemExit(main())

