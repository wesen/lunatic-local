"""Check Git objects added by this project before publishing the full research branch."""
import gzip, os.path, re, subprocess, sys
from collections import Counter

archive="archive" in sys.argv
base="3b3fc97b35c64f1d2980006cc24f518d61032932" if archive else "2f366c82afd8957118ec0a5f4e38f74fd9995d72"
ref="refs/heads/gb10-research" if "archive" not in sys.argv else "refs/heads/gb10-research-v045"
url="ssh://git@github.com/wesen/lunatic-local.git"
def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

# Inspect the named history only. Report locations and types, never matched values.
tests={
    "private key":rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----",
    "hf token":rb"hf_[A-Za-z0-9]{24,}",
    "access token":rb"(?<![A-Za-z0-9_])(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|xox[baprs]-|AIzaSy|glpat-)[A-Za-z0-9_-]{24,}",
    "authorization":rb"(?i)(?:bearer |Authorization:\s*Basic )[a-z0-9+/=_.-]{16,}",
    "signed link":rb"(?i)[?&](?:x-amz-signature|x-amz-security-token|Signature|access_token|api_key|token)=[a-z0-9%+_./-]{15,}",
    "secret setting":rb'''(?i)\b(?:password|secret|api[_-]?key|aws_secret_access_key|hf_token|github_token|oauth_token)\b["']?\s*[:=]\s*["']?[a-z0-9._+%/-]{16,}''',
    "AWS identifier":rb"(?:ASIA|AKIA)[0-9A-Z]{16}",
    "URL with credentials":rb"(?i)https?://[^/\s@:]+:[^/\s@]{4,}@",
}
checks={k:re.compile(p) for k,p in tests.items()}
def inspect(data):
    return [k for k,rx in checks.items() if rx.search(data)]
assert inspect(b"hf_"+b"a"*36)==["hf token"]
assert inspect(gzip.decompress(gzip.compress(b"Authorization: Bearer "+b"a"*28)))==["authorization"]
assert not inspect(b"benign model output")

def verify(head):
    count=Counter()
    issues=[]
    paths=git("rev-list","--objects",base+".."+head).splitlines()
    with subprocess.Popen(["git","cat-file","--batch"],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for obj in paths:
            oid,_,path=obj.partition(" ")
            proc.stdin.write((oid+"\n").encode())
            proc.stdin.flush()
            found,kind,length=proc.stdout.readline().split()
            assert found.decode()==oid
            payload=proc.stdout.read(int(length))
            assert len(payload)==int(length) and proc.stdout.read(1)==b"\n"
            if kind not in (b"blob",b"commit"):continue
            count[kind.decode()]+=1
            count["stored_bytes"]+=len(payload)
            if payload.startswith(b"\x1f\x8b"):
                payload=gzip.decompress(payload)
                count["gzip"]+=1
            count["examined_bytes"]+=len(payload)
            extra=["excluded basename"] if os.path.basename(path) in {".env","id_rsa","id_ed25519",".netrc",".git-credentials"} else []
            for name in extra+inspect(payload):
                issues.append((name,oid,path))
    print("REVIEW",head,dict(count),"findings",len(issues),flush=True)
    for issue in issues:print(*issue)
    if issues:raise SystemExit(1)

if __name__=="__main__":
    assert sys.argv[1:] in ([],["push"],["push","archive"])
    head=git("rev-parse","gb10-research-v045" if archive else "HEAD")
    assert git("branch","--show-current")=="main"
    git("merge-base","--is-ancestor",base,head)
    verify(head)
    if sys.argv[1:]:
        assert git("remote","get-url","--push","fork")==url
        subprocess.run(["git","push","fork",head+":"+ref],check=True)
        remote=git("ls-remote","--exit-code","fork",ref).split()[0]
        assert head==remote
        print("VERIFIED",ref,remote)
