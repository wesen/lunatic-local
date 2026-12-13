import re
from collections import Counter
from pathlib import Path
log=Path('counts.txt').read_text()
line=next(x for x in log.splitlines() if 'out=128 ' in x)
rounds,accepted=map(int,re.search(r'rounds=(\d+) drafted=\d+ accepted=(\d+)',line).groups())
hist=list(map(int,re.search(r'w_hist=\[(.*?)\]',line)[1].split(', ')))
tail=127-accepted-rounds
assert 0<=tail<=1
hist[0]+=tail
data=[list(map(int,row.split()[1:])) for row in Path('routes.txt').read_text().splitlines() if row.startswith("ROUTE ")]
data=data[-44*(rounds+tail):]
assert all(hits==8*w for w,n,k,hits in data)
assert Counter(r[0] for r in data)==Counter({w+1:44*x for w,x in enumerate(hist) if x})
print(line)
print('width visits descriptors second_groups pairs')
for w in sorted(set(r[0] for r in data)):
    group=[r for r in data if r[0]==w]
    print(w,len(group),*[sum(r[i] for r in group) for i in (1,2,3)])
print('total',len(data),*[sum(r[i] for r in data) for i in (1,2,3)])
