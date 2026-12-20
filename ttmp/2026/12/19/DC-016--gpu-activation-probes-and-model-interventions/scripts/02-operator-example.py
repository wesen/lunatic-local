"""Generate a reviewable private operator policy and individual attach/replace artifacts.

Run on the serving host so the path matches the registered model.
    python3 02-operator-example.py /absolute/path/to/model private
    lunatic-local serve /absolute/path/to/model --program-socket private/control.sock
    lunatic-local programs --socket private/control.sock attach block private/read.json
    lunatic-local programs --socket private/control.sock replace block private/steer.json
The last command must fail on an observation-only server. For an intervention
experiment, start a separate server with the additional serve option
    --activation-policy private/policy.json
The policy admits zero and unit steering only. Replace read with zero or steer.
Send a generation request, then use the socket's drain block and detach block.
Each event lists phase, site, stage, rows, selected, finite, zeros, nonfinite,
sum, squares, maximum, layer and revision, in that order. Phases 0/1/2 are
prefill/ordinary decode/verification. This example targets MLP input site 0.
"""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("model", type=Path)
parser.add_argument("private", type=Path)
args = parser.parse_args()
model = args.model.resolve(strict=True)
config = json.loads((model / "config.json").read_text())
hidden = config.get("text_config", config).get("hidden_size", config.get("hidden_size"))
if not isinstance(hidden, int) or hidden < 1:
    parser.error("expected a positive hidden_size")
args.private.mkdir(mode=0o700)
fields = ["phase", "site", "stage", "rows", "selected", "finite", "zeros",
          "nonfinite", "sum", "squares", "maximum", "layer", "revision"]
code = [{"line": 1, "op": {"field": [i, key]}} for i, key in enumerate(fields)]
code.append({"line": 2, "op": {"emit": list(range(len(fields)))}})


def save(name, value):
    path = args.private / (name + ".json")
    with path.open("x") as out:
        path.chmod(0o600)
        json.dump(value, out, separators=(",", ":"))
    print(path)


save("policy", {"model": str(model), "allow_ablation": False,
                "steering": {"id": "alternating", "layer": 0, "scales": [0, 1],
                             "values": [1 if i % 2 == 0 else -1 for i in range(hidden)]}})
for name, operation in [("read", {"probe": "mlp_input"}),
                        ("zero", {"steer": {"vector": "alternating", "scale": 0}}),
                        ("steer", {"steer": {"vector": "alternating", "scale": 1}})]:
    save(name, {"version": 1, "hook": "activation_summary", "code": code,
                "activation": {"model": str(model), "layer": 0, "operation": operation}})
