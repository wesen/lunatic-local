"""Fit two size predictors from GB10-028 only. Pass its scripts/ directory."""
import gzip, json, struct, sys
from pathlib import Path
from collections import Counter
import numpy as np

root = Path(sys.argv[1])
data = []
with gzip.open(root/'routes.bin.gz') as stream:
    for line in (root/'04-routes.txt').read_text().splitlines():
        if not line.startswith('TRACE '):
            continue
        w = int(line.split()[2])
        block, _ = json.JSONDecoder().raw_decode(line.split(' ', 7)[7])
        assert len(block) == w
        counts = []
        for _ in range(40):
            record = struct.unpack('<129I', stream.read(129*4))
            hist = Counter(record[1:1+8*w])
            assert record[0] == sum((c+7)//8 for c in hist.values())
            counts.append([len(hist), record[0]])
        data.append([w, w-len(set(block)), *np.mean(counts, axis=0)])
    assert not stream.read()

# Fit a common slope for repeated input IDs after removing width effects.
# Pool across widths so the two models can learn different slopes. For any
# one block of <=8 rows the two observed labels coincide.
rows = np.asarray(data)
means = {w: rows[rows[:,0]==w].mean(axis=0) for w in (4,8,12,16)}
within = np.stack([r-means[r[0]] for r in rows])
coeff = np.linalg.lstsq(within[:,1:2],within[:,2:],rcond=None)[0][0]
model = {}
for j, name in enumerate(['distinct','groups']):
    # Normalize predicted incremental work by the training mean to preserve
    # the confidence rule at mean repetition. This is a cost proxy, not time.
    delta = means[8][2+j]-means[4][2+j]
    model[name] = float(coeff[j]/delta)
model['mean_extra_repeats'] = float(means[8][1]-means[4][1])
print('training widths, mean repeated IDs, distinct experts and work groups:',file=sys.stderr)
for w, m in means.items():
    print(w, len(rows[rows[:,0]==w]), m[1:],file=sys.stderr)
print('within-width slopes',coeff,file=sys.stderr)
print(json.dumps(model,indent=2))
