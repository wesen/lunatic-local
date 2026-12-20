"""Check native, observation and generated traces, excluding measurements."""
import json
import sys
from pathlib import Path


def read(path):
    cases = []
    for line in Path(path).read_text().splitlines():
        if not line.startswith('TRACE '):
            continue
        case = json.loads(line[6:])
        for row in case['rounds']:
            for key in ('elapsed_us', 'control_ns', 'forced'):
                row.pop(key, None)
        cases.append(case)
    return cases


native = read(sys.argv[1])
assert len(native) == 192 + 4
for path in sys.argv[2:]:
    result = read(path)
    assert len(result) == len(native)
    for i, (before, after) in enumerate(zip(native, result)):
        assert before == after, (i, before, after)
    print(path, len(native), 'cases,', sum(len(c['rounds']) for c in native), 'rounds matched')
