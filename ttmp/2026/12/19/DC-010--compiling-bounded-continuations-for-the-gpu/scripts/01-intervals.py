"""Export the CUPTI intervals needed by 02-bound.py from the Nsight Systems SQLite file."""
import sqlite3, json, sys
from bisect import bisect_right

db = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
graphs = list(db.execute("""
    SELECT g.start,g.end,r.start,r.end,g.streamId,g.graphExecId,g.correlationId
    FROM CUPTI_ACTIVITY_KIND_GRAPH_TRACE g
    JOIN CUPTI_ACTIVITY_KIND_RUNTIME r USING(correlationId)
    JOIN StringIds s ON s.id=r.nameId
    WHERE s.value='cuGraphLaunch' ORDER BY g.start"""))
work = []
for kind in ("KERNEL","MEMCPY","MEMSET"):
    work.extend(db.execute(f"SELECT start,end,streamId FROM CUPTI_ACTIVITY_KIND_{kind}"))
work.sort()
ends = {}
for a,b,s in work:
    ends.setdefault(s, []).append(b)
for v in ends.values():
    v.sort()
rows = [json.loads(line[5:]) for line in open(sys.argv[2]) if line.startswith("GAPS ")]
assert len(graphs) == sum(len(r["rounds"]) for r in rows)
stream = graphs[0][4]
index = 0
for req in rows:
    previous = None
    for seq, r in enumerate(req["rounds"]):
        start, end, launch, submitted, sid, graph, corr = graphs[index]
        index += 1
        assert sid == stream and r["graph"]
        # The last auxiliary operation before the first graph completes
        # draft preparation. Charge the whole subsequent interval.
        if previous is None:
            j = bisect_right(ends[sid], start)
            assert j
            previous = ends[sid][j-1]
        assert previous <= start
        intervals = []
        cursor = previous
        for a,b,_ in work:
            if a >= start:
                break
            if b > cursor:
                intervals.append([max(a,cursor), min(b,start)])
                cursor = min(b,start)
        busy = sum(b-a for a,b in intervals)
        print(json.dumps(dict(generation=req["generation"], seq=seq, graph=graph, stream=sid,
              correlation=corr, ready=previous, submit=launch, submitted=submitted, start=start,
              end=end, busy=busy, uncovered=start-previous-busy),separators=(",",":")))
        previous=end
