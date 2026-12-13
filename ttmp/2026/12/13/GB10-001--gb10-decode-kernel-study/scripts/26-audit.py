"""Offline audit of published tables against archived observations."""
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
book = next((root.parent / 'reference').glob('02-*.md')).read_text()
def data(i):
    return (root / f'{i:02d}-results.txt').read_text()

for file_no, section in [(11,6),(23,13),(25,14)]:
    raw = data(file_no)
    rows = [x.split() for x in raw.splitlines() if re.match(r'^[012] (code|math|prose) ',x)]
    assert len(rows)==9
    hashes = {}
    for rep in range(3):
        block=rows[rep*3:rep*3+3]
        assert [r[1] for r in block]==['code','prose','math']
        expected=f'| {rep} |'
        for idx,name,rate,n,ttft,digest,deltas in block:
            assert int(idx)==rep and n==deltas=='160'
            assert hashes.setdefault(name,digest)==digest
            expected+=f' {float(rate):.2f} · {float(ttft):.2f} |'
        assert expected in book.split(f'## E{section:02d} ·')[1].split('## ')[0]
    med=float(re.search(r'^median (\S+)',raw,re.M)[1])
    assert round(med,2)==statistics.median(float(x[2]) for x in rows)
    assert str(med) in book
    if file_no==11:
        dev=hashes
    elif file_no==23:
        spec=hashes
        assert [k for k in dev if dev[k]!=spec[k]]==['prose']
    else:
        assert all(hashes[k]!=spec[k] for k in hashes)
    print('HTTP',file_no,'median',med)

samples=data(7).splitlines()[1:33]
for v in range(8):
    row=f'| {v} |'
    for b in range(4):
        s=samples[8*b+v]
        assert f'batches={8<<b} ' in s and f'v={v} bit_equal=1' in s
        t=float(re.search(r'median=(\S+)',s)[1])
        # Times and median were independently rounded to 0.01 us.
        assert abs(statistics.median(map(float,s.split()[5:11]))-t)<=0.010001
        row+=f' {t:.2f} |'
    assert row in book
print('Expert sweep: 32 medians checked')
for width in [9,12,16]:
    row=f'| {width} |'
    for v in range(3):
        vals=re.findall(fr'width={width} variant={v} us=(\S+) equal=1',data(20))
        assert len(vals)==6
        row+=f' {round(statistics.median(map(float, vals)),4)} |'
    assert row in book
print('Paired W2: 9 medians checked')
raw=(root/'20-routing-records.txt').read_text()
with tempfile.TemporaryDirectory() as d:
    for prefix,name in [('[spec]','counts'),('ROUTE','routes')]:
        Path(d,name+'.txt').write_text('\n'.join(x for x in raw.splitlines() if x.startswith(prefix)))
    census=subprocess.check_output([sys.executable,root/'20-count.py'],cwd=d,text=True)
    assert census.strip() in data(20)
    for line in census.splitlines()[2:]:
        assert '| '+' | '.join(line.replace('total','Total').split())+' |' in book
assert re.findall(r'test result: ok. (\d+) passed',data(21))==['14','11','7']
assert data(3).count('.cu.cubin CUDA_SUCCESS')==14
assert '3/5 exact' in data(23)
print('Routing, clean suites, module load and release fixture summary checked')
