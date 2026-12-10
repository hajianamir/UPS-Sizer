"""CI probe: prove the CHM help container is compiled into dist/Phylax.exe.

Reads the real PyInstaller archive table of contents (via PyInstaller's own
reader, so entry compression never matters), writes a short evidence report,
and exits non-zero when the ``phylax/help/Phylax_Help.chm`` entry is absent.
Usage: ``python packaging/probe_exe_help.py [exe] [report]``.
"""
import sys
from pathlib import Path


def _toc_names(exe: str) -> tuple[list[str], str]:
    from PyInstaller.archive.readers import CArchiveReader

    toc = CArchiveReader(exe).toc
    if hasattr(toc, "keys"):
        return [str(key) for key in toc.keys()], "keys"
    if hasattr(toc, "data"):
        return [str(key) for key in toc.data.keys()], "data"
    if hasattr(toc, "entries"):
        return [str(entry.name) for entry in toc.entries], "entries"
    return [str(name) for name in list(toc)], "iter"


def main() -> int:
    exe = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/Phylax.exe")
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "packaging-output/help_proof.txt")
    lines = [f"exe={exe} size={exe.stat().st_size}"]
    names: list[str] = []
    try:
        names, shape = _toc_names(str(exe))
        lines.append(f"archive_toc_entries={len(names)} toc_shape={shape}")
    except Exception as exc:  # noqa: BLE001 - diagnostics must never crash the report
        lines.append(f"archive_reader_failed={exc!r}")
    normalized = {name: name.replace("\\", "/") for name in names}
    help_entries = sorted({name for name, flat in normalized.items() if "/help/" in flat})
    chm = sorted({name for name, flat in normalized.items() if flat.endswith("phylax/help/Phylax_Help.chm")})
    lines.append(f"help_archive_entries={len(help_entries)}")
    lines.extend(f"  toc: {entry}" for entry in help_entries[:60])
    if chm:
        lines.append(f"VERDICT=PASS chm_archive_entry={chm[0]}")
    else:
        raw = exe.read_bytes().decode("ascii", errors="ignore")
        lines.append(f"bytescan_name_fwd={raw.count('phylax/help/Phylax_Help.chm')}")
        lines.append("bytescan_name_bwd=" + raw.count("phylax\\help\\Phylax_Help.chm"))
        lines.append(f"bytescan_itsf={raw.count('ITSF')}")
        lines.append(f"bytescan_chm_ext={raw.count('.chm')}")
        lines.append("VERDICT=FAIL chm entry missing from archive table of contents")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if chm else 1


if __name__ == "__main__":
    raise SystemExit(main())
