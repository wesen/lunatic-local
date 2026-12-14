#!/usr/bin/env python3
"""Extract only public Ubuntu development files under this ticket. Never install into /usr."""
import hashlib
from pathlib import Path
import subprocess
import sys

base=Path(__file__).resolve().parent/".external"
deb=base/"packages"
root=base/"deps"
lib=root/"usr/lib/aarch64-linux-gnu"
packages=["liburing2","liburing-dev","libhwloc15","libhwloc-dev","libjpeg-turbo8-dev",
          "libavformat-dev","libavcodec-dev","libavutil-dev","libswscale-dev","libswresample-dev",
          "libcurl4-openssl-dev"]
versions={"liburing":"2.5-1build1","libhwloc":"2.10.0-1build1","libjpeg":"2.1.5-2ubuntu2","libcurl":"8.5.0-2ubuntu10"}
def extract(name):
    version=next((v for p,v in versions.items() if name.startswith(p)),"7:6.1.1-3ubuntu5")
    meta=subprocess.check_output(["apt-cache","show",name+"="+version],text=True)
    fields=dict(row.split(": ",1) for row in meta.split("\n\n")[0].splitlines() if ": " in row and not row.startswith(" "))
    assert fields["Version"]==version and fields["Package"]==name and fields["Architecture"]=="arm64"
    filename=fields["Filename"]
    assert filename.startswith(("pool/main/","pool/universe/")) and filename.endswith("_arm64.deb")
    sha=fields["SHA256"]
    url="https://ports.ubuntu.com/ubuntu-ports/"+filename
    dst=deb/Path(filename).name
    if not dst.is_file() or hashlib.sha256(dst.read_bytes()).hexdigest()!=sha:
        subprocess.run(["curl","-qfsSL","--retry","3",url,"-o",str(dst)],check=True)
    assert hashlib.sha256(dst.read_bytes()).hexdigest()==sha
    print("PACKAGE",name,version,sha,dst.stat().st_size,url)
    subprocess.run(["dpkg-deb","-x",str(dst),str(root)],check=True)

assert (Path("slim/.probe-root")).is_file()
deb.mkdir(parents=True,exist_ok=True)
root.mkdir(exist_ok=True)
if sys.argv[1:]==["probe"]:
    extract(packages[0])
    print("PROBE", [p.name for p in lib.glob("liburing*")])
    assert (lib/"liburing.so.2").is_file()
else:
    for name in packages:extract(name)
    # Retain system runtimes of FFmpeg, curl and JPEG. Provide the development symlink targets.
    for link in sorted(lib.glob("*.so")):
        if link.is_symlink() and not link.exists():
            target=link.readlink()
            assert len(target.parts)==1
            system=Path("/usr/lib/aarch64-linux-gnu")/target
            assert system.is_file(),system
            (lib/target).symlink_to(system)
            print("RUNTIME",link.name,system)
    for path in sorted((lib/"pkgconfig").glob("*.pc")):
        s=path.read_text()
        s=s.replace("=/usr","="+str(root/"usr"))
        path.write_text(s)
        print("CONFIG",path.name)
