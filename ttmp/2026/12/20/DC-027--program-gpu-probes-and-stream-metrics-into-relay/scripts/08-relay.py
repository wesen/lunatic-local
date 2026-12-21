"""Run against pnpm-built assets from checkout root. No server or credentials."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

DIST = Path("tools/decoding-compiler/workbench/dist").resolve()
OUT = Path(__file__).resolve().parents[1] / "various"
MODE = dict(name="ScoreMargins", ref="ScoreMargins@8", programs=["Margins@7"])
PLAN = dict(program="Margins", revision=7, site="target_projection", units="score",
            map=[], counter="rows", histogram="gap", edges=[0.25, 1],
            channel="closeChoice", threshold=0.25)
SOURCE = dict(name="margins.inference", source="// Synthetic export fixture", hash="test",
              live=dict(modes=[MODE], source="// Synthetic export fixture"))


def fixture():
    for i, rows in enumerate([49, 57], start=1):
        cid = str(i)
        yield dict(type="inference.start", id=cid, mode=MODE, programs=MODE["programs"], probes=[PLAN])
        yield dict(type="text.delta", id=cid, text="Private reply")
        yield dict(type="program.event", id=cid, program="Margins", revision=7, seq=2, sequence=1,
                   channel="closeChoice", hook="logits", value=dict(head=0, row=0, gap=0.125))
        yield dict(type="program.result", id=cid, program="Margins", revision=7, probe=PLAN,
                   value=dict(rows=rows, gap={"0": i, "1": 3, "2": rows-i-3}),
                   probe_complete=True, lost=0, device_lost=i-1, dropped=0)
        yield dict(type="inference.complete", id=cid, queue_us=0, run_us=1000000,
                   usage=dict(completion_tokens=1, prompt_tokens=1, cached_tokens=0))
    yield dict(type="turn.done")


def route(request):
    path = urlsplit(request.request.url).path
    if path == "/api/state":
        request.fulfill(json=dict(projectId="test", project="fixture", files=[SOURCE]))
    elif path == "/api/files":
        request.fulfill(json=[])
    elif path == "/api/changes":
        request.fulfill(status=204)
    elif path == "/api/turn":
        request.fulfill(body="".join(json.dumps(e) + "\n" for e in fixture()))
    else:
        file = (DIST / (path.lstrip("/") or "index.html")).resolve()
        if file.is_relative_to(DIST) and file.is_file():
            request.fulfill(path=file)
        else:
            request.fulfill(status=404)


with TemporaryDirectory() as tmp, sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    page = browser.new_page(viewport={"width": 1536, "height": 1540})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("http://127.0.0.1:4175/**", route)
    page.goto("http://127.0.0.1:4175/")
    field = page.locator(".comp textarea")
    field.fill("Private prompt")
    field.press("Enter")
    totals = page.locator(".statsWidget").filter(has_text="Evaluated rows")
    expect(totals).to_contain_text("106")
    expect(totals).to_contain_text("calls 1, 2")
    panel = page.locator(".chartWidget").filter(has_text="Margin distribution")
    expect(panel).to_contain_text("edges 0.25, 1")
    expect(panel).to_contain_text("1 device omission")
    expect(page.locator(".tableWidget").filter(has_text="closeChoice").locator("tbody tr")).to_have_count(2)
    expect(panel.locator("rect.bin")).to_have_count(3)
    page.locator(".inspectBody").evaluate("(e) => e.scrollTop = e.scrollHeight")
    panel.locator("rect.bin").last.hover()
    expect(panel.locator(".tip")).to_contain_text("Evaluated rows 97")
    page.locator(".inspect").screenshot(path=OUT / "02-probe-aggregation.png")

    def offline(button, counts, calls):
        button.click()
        with page.expect_download() as wait:
            page.locator(".menu").get_by_text("HTML · .html", exact=True).click()
        file = Path(tmp) / "metrics.html"
        wait.value.save_as(file)
        assert "Private prompt" not in file.read_text() and "Private reply" not in file.read_text()
        viewer = browser.new_page()
        viewer.on("pageerror", lambda error: errors.append(str(error)))
        viewer.context.set_offline(True)
        viewer.goto(file.as_uri())
        expect(viewer.locator(".metrics-report")).to_contain_text("Margins@7 · Margin distribution")
        expect(viewer.locator(".metrics-report")).to_contain_text("edges 0.25, 1")
        data = viewer.evaluate("window.__relay.DATA")
        expect(viewer.locator("rect.bin")).to_have_count(3)
        chart, = [w for w in data["objs"] if w["kind"] == "chart"]
        assert [r["count"] for r in chart["props"]["rows"]] == counts
        if calls:
            assert len(data["metrics"]["invocations"]) == calls
            assert data["metrics"]["probes"][0]["rows"] == sum(counts)
        else:
            assert "invocations" not in data["metrics"] and len(data["objs"]) == 1
        print(data["metrics"]["scope"], counts, chart["props"]["caption"])
        viewer.close()

    offline(page.get_by_role("button", name="Export metrics", exact=True), [3, 6, 97], 2)
    page.get_by_title("Invocation", exact=True).select_option("1")
    expect(totals).to_contain_text("49")
    expect(panel).not_to_contain_text("calls 1, 2")
    offline(panel.get_by_role("button", name="Export Margins@7 · Margin distribution"), [1, 3, 45], 0)
    panel.get_by_role("button", name="↗ tile", exact=True).click()
    expect(page.locator(".app").filter(has_text="edges 0.25, 1").last).to_contain_text("calls 1")
    widget = page.evaluate("Array.from(S.objs.values()).find(o => o.kind === 'chart')")
    assert [r["count"] for r in widget["props"]["rows"]] == [1, 3, 45]
    print("Tile", widget["title"], widget["props"]["caption"])
    assert not errors, errors
    browser.close()
