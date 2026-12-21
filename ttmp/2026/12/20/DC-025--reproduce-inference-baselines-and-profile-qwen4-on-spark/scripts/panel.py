"""Run in a new working directory per build. See 03-runbook.md for inputs."""
from pathlib import Path
import argparse
import json
import subprocess
import time
import urllib.request

import paired

PORT = 18825
BINARY = "./lunatic-local"
SOCKET = "private/observer.sock"


def main(revision):
    archive = paired.read(Path("archive.json"))
    weights = Path("weights.txt").read_text().splitlines()
    relevant = [w for w in archive["weights"] if "../dense/" not in w and "dc11-" not in w]
    if not set(relevant) <= set(weights):
        raise ValueError("weight, tokenizer or config identity differs")
    if paired.digest(Path("schedule.json")) != archive["schedule"]:
        raise ValueError("schedule changed")
    for name, digest in archive["programs"].items():
        if paired.digest(Path("dc11-" + name + ".json")) != digest:
            raise ValueError("historical program changed: " + name)
    Path("dc11-weights.txt").write_text("\n".join(weights) + "\n")
    Path("private").mkdir(mode=0o700)
    args = [BINARY, "serve", "../../q4", "--draft", "../../draft", "--ctx", "4096",
            "--chunk", "512", "--slots", "1", "--host", "127.0.0.1", "--port",
            str(PORT), "--program-socket", SOCKET]
    paired.write(Path("acquisition.json"), dict(
        revision=revision, argv=args, toolkit="77ed3c7d9e241c78129c1a7efa9f8ce2c9ae08b4",
        graph="default", platform=subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv"], text=True),
        resident=subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=process_name", "--format=csv"], text=True),
        clock=time.get_clock_info("perf_counter").implementation,
        files={p: paired.digest(Path(p)) for p in ["paired.py", "capture.py", "observatory.py",
                                                    "dc11-questions.jsonl", BINARY]}))
    with open("server.log", "x") as log:
        proc = subprocess.Popen(args, env={}, stdout=log, stderr=subprocess.STDOUT)
        try:
            while proc.poll() is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/v1/models") as response:
                        json.load(response)
                except OSError:
                    time.sleep(.2)
                    continue
                if not Path(SOCKET).is_socket():
                    raise RuntimeError("private socket missing")
                paired.acquire("evaluate", argparse.Namespace(
                    port=PORT, socket=SOCKET, binary=BINARY, questions=Path("dc11-questions.jsonl")))
                return
            raise RuntimeError("server exited, see server.log")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    main(cli.parse_args().revision)
