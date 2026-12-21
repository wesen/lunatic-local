"""Summarize the DC-026 Rust test log. All times are CUDA event microseconds."""
import json
from pathlib import Path
from statistics import median


def analyze(path):
    intervals = {}
    for line in path.read_text().splitlines():
        # --nocapture prefixes the first line with the test name.
        if 'intervals {' in line:
            sample = json.loads(line.rsplit('intervals ', 1)[1])
            assert sample['vocab'] == 248320
            key = sample['rows'], sample['replay']
            assert key not in intervals
            intervals[key] = sample
        elif 'row summaries matched=' in line:
            print('row summaries matched=' + line.split('matched=', 1)[1])
    print('rows replay fused_us staged_us paired_saved_us paired_min_us paired_max_us')
    for n in (1, 4, 8, 12, 16, 32):
        for replay in (False, True):
            sample = intervals[n, replay]
            a, b = sample['fused_us'], sample['staged_us']
            assert len(a) == len(b) == 31
            saved = [staged - fused for fused, staged in zip(a, b)]
            print(n, int(replay), *(round(x, 3) for x in (
                median(a), median(b), median(saved), min(saved), max(saved))))


if __name__ == '__main__':
    analyze(Path(__file__).with_name('04-device.txt'))
