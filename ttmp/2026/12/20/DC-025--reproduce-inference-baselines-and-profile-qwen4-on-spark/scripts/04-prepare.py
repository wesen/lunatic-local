"""Reconstruct DC-011 from archived source and frozen fits, with no training."""
from pathlib import Path
from shutil import copyfile
import sys

HERE = Path(__file__).resolve().parent
ARCHIVE, = HERE.parents[2].glob("19/DC-011*/scripts")
sys.path.insert(0, str(ARCHIVE))
import paired


def prepare(out):
    out.mkdir(mode=0o700)
    for stage in ("fixed", "fit"):
        file = stage + "-programs.json"
        definitions = paired.read(ARCHIVE / file)
        paired.compile_programs(out, stage, {k: d["source"] for k, d in definitions.items()})
        if paired.digest(out / file) != paired.digest(ARCHIVE / file):
            raise ValueError("artifact digests differ from DC-011")
    for file in ("schedule.json", "paired.py"):
        copyfile(ARCHIVE / file, out / file)
    for file in ("capture.py", "observatory.py"):
        copyfile(Path("tools/decoding-compiler") / file, out / file)
    copyfile(HERE / "panel.py", out / "panel.py")
    copyfile(ARCHIVE / "evaluate-manifest.json", out / "archive.json")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
