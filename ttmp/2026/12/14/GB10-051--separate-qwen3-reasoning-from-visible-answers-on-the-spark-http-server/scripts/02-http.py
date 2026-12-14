"""Run the same OpenAI chat and Responses clients against a controlled server."""
from pathlib import Path
import http.client,json,runpy,sys
port,family=sys.argv[1:]
c=http.client.HTTPConnection("127.0.0.1",int(port),timeout=120)
c.request('GET','/v1/models')
model=json.loads(c.getresponse().read())["data"][0]["id"]
c.close()
common=runpy.run_path('repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py')
def ask(label,text,limit,effort):
    out=[]
    for stream in [False,True]:
        x=common["send"](int(port),model,label,[common["msg"](text)],limit,stream=stream,
            reasoning_effort=effort,chat_template_kwargs={"enable_thinking":effort!="none"})
        out.append((x["digest"],x["usage"]["completion_tokens"],x["finish"]))
    print("MATCH",family,label,out[0]==out[1])
ask("arithmetic",common["ARITH"],64,"none")
ask("structured",common["SCHEMA"],64,"none")
ask("reasoning","What is the product of 17 and 24? Return only the number.",64,"low")
runpy.run_path('merge50/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/05-client.py')
