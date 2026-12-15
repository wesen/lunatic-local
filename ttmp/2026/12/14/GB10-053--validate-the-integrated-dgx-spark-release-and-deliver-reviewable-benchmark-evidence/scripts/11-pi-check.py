"""Report only event types and counts for Pi's LAN reasoning test."""
import json, subprocess
for mode in ["off","high"]:
    result=subprocess.run(["pi","--no-session","--no-skills","--no-extensions","--no-tools",
        "--no-context-files","--model","bling/q4","--thinking",mode,"--mode","json",
        "--system-prompt","Answer with just the number.","-p","What is 17 times 24?"],
        cwd="/tmp", text=True, check=True, stdout=subprocess.PIPE)
    events=[json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    reply=[e["message"] for e in events if e.get("type")=="message_end" and e["message"]["role"]=="assistant"][-1]
    kinds=[p["type"] for p in reply["content"]]
    text="".join(p["text"] for p in reply["content"] if p["type"]=="text").strip()
    print(mode, kinds, reply["usage"]["output"], "correct",text=="408",flush=True)
    assert text=="408"
