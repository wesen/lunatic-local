"""Check Relay exports using two synthetic calls and a private Chrome profile."""

import argparse, csv, json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("--chrome")
parser.add_argument(
    "--dist", type=Path, default=Path("tools/decoding-compiler/workbench/dist")
)
args = parser.parse_args()
ticket = Path(__file__).resolve().parents[1]
out = ticket / "various"
mode = {"name": "Trace", "ref": "Trace@9", "programs": ["RoundTrace@7"]}
src = {
    "name": "trace.inference",
    "source": "// Export fixture",
    "hash": "test",
    "live": {"modes": [mode], "source": "// Export fixture"},
}
state = {"projectId": "test", "project": "fixture", "files": [src]}
wire = []
for i, count in enumerate((501, 2), start=1):
    cid = str(i)
    wire.append(
        dict(type="inference.start", id=cid, mode=mode, programs=mode["programs"])
    )
    wire.append(dict(type="text.delta", id=cid, text="Private response"))
    for j in range(count):
        wire.append(
            dict(
                type="program.event",
                id=cid,
                seq=j + 1,
                sequence=j + 1,
                program="RoundTrace",
                revision=7,
                channel="round",
                hook="round_end",
                value=dict(width=4 * (1 + j % 4), matched=j % 4, elapsed=14),
            )
        )
    wire.append(
        dict(
            type="program.result",
            id=cid,
            program="RoundTrace",
            revision=7,
            lost=0,
            dropped=i - 1,
            value=dict(
                accepted=2,
                evaluated=4,
                latency={"4": {"14": 2}},
                note="record-" + cid + " </script><script>window.leaked=true</script>",
            ),
        )
    )
    wire.append(
        dict(
            type="inference.complete",
            id=cid,
            usage=dict(prompt_tokens=i, cached_tokens=0, completion_tokens=count),
            run_us=1000000,
            queue_us=0,
        )
    )
wire.append(dict(type="turn.done"))


def route(r):
    path = urlsplit(r.request.url).path
    if path == "/api/state":
        r.fulfill(json=state)
    elif path == "/api/files":
        r.fulfill(json=[])
    elif path == "/api/changes":
        r.fulfill(status=204)
    elif path == "/api/turn":
        r.fulfill(body="".join(json.dumps(e) + "\n" for e in wire))
    else:
        file = (args.dist / (path.lstrip("/") or "index.html")).resolve()
        if file.is_relative_to(args.dist.resolve()) and file.is_file():
            r.fulfill(path=file)
        else:
            r.fulfill(status=404)


with TemporaryDirectory() as tmp, sync_playwright() as p:
    browser = p.chromium.launch(executable_path=args.chrome)
    page = browser.new_page(viewport={"width": 1536, "height": 1040})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("http://127.0.0.1:4175/**", route)
    page.set_default_timeout(8000)
    page.on("requestfailed", lambda r: print("Request failure", r.url, r.failure))
    page.on(
        "console",
        lambda m: print(m.location, m.text[:180]) if m.type == "error" else None,
    )

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def option(label):
        return page.locator(".menu").get_by_text(label, exact=True)

    def download(action):
        with page.expect_download() as wait:
            action.click()
        item = wait.value
        dest = Path(tmp) / item.suggested_filename
        item.save_as(dest)
        assert dest.stat().st_size
        print(dest.name, dest.stat().st_size)
        return dest

    def offline(file, number, rows, chat=False):
        content = file.read_text()
        assert ("Private response" in content) == chat
        assert ("Private prompt" in content) == chat
        viewer = browser.new_page(viewport={"width": 1120, "height": 1140})
        viewer.on("pageerror", lambda e: errors.append(str(e)))
        viewer.context.set_offline(True)
        viewer.goto(file.as_uri())
        expect(viewer.locator(".metrics-report")).to_be_visible()
        expect(viewer.locator(".chart svg .s1")).to_have_count(1)
        data = viewer.evaluate("window.__relay.DATA")
        assert not viewer.evaluate("window.leaked")
        assert len(data["objs"]) == number
        chart = next(w for w in data["objs"] if w["kind"] == "chart")
        assert len(chart["props"]["rows"]) == rows
        assert not data["chats"]
        return viewer, data["metrics"]

    try:
        page.goto("http://127.0.0.1:4175/")
        ta = page.locator(".comp textarea")
        ta.fill("Private prompt")
        ta.press("Enter")
        expect(page.locator(".subrow").last).to_contain_text("503 events")
        expect(page.locator(".chartWidget")).to_contain_text("last 500")
        button("Export metrics").click()
        page.screenshot(path=out / "dc023-export-menu.png")
        viewer, report = offline(download(option("HTML · .html")), 4, 503)
        assert len(report["invocations"]) == 2 and report["losses"]
        viewer.get_by_text("Usage & GPU execution", exact=True).first.click()
        expect(viewer.locator(".yaml .tk").first).to_be_visible()
        viewer.get_by_text("Program events · 501", exact=True).click()
        expect(viewer.locator("details[open]").last.locator("pre")).to_contain_text(
            '"sequence":501'
        )
        viewer.locator(".metrics-report h1").scroll_into_view_if_needed()
        viewer.screenshot(path=out / "dc023-offline-metrics.png")
        viewer.close()
        button("Export metrics").click()
        option("Choose panels…").click()
        page.get_by_label("Generation", exact=True).uncheck()
        page.get_by_label("Model calls", exact=True).uncheck()
        page.screenshot(path=out / "dc023-choose-panels.png")
        viewer, report = offline(download(button("Export HTML")), 2, 503)
        assert "invocations" not in report
        assert "record-1" not in viewer.locator("#relay-data").text_content()
        viewer.close()
        graph = page.locator(".chartWidget").get_by_role(
            "button", name="Export", exact=False
        )
        for label in (
            "HTML · .html",
            "CSV · .csv",
            "SVG · .svg",
            "PNG · .png",
            "Markdown · .md",
            "PDF · .pdf",
        ):
            graph.click()
            dest = download(option(label))
            if dest.suffix == ".html":
                viewer, report = offline(dest, 1, 503)
                assert "invocations" not in report
                viewer.close()
            if dest.suffix == ".csv":
                assert len(list(csv.reader(dest.open()))) == 504
            if dest.suffix == ".svg":
                assert "<svg" in dest.read_text()
            if dest.suffix == ".png":
                assert dest.read_bytes().startswith(b"\x89PNG")
            if dest.suffix == ".md":
                assert "$" not in dest.read_text()
            if dest.suffix == ".pdf":
                assert dest.read_bytes().startswith(b"%PDF")
        button("Export Model calls").click()
        calls = download(option("CSV · .csv"))
        assert len(list(csv.reader(calls.open()))) == 3
        button("Export Generation").click()
        stats = download(option("HTML, no scripts · .html"))
        assert "<script>" not in stats.read_text() and "Throughput" in stats.read_text()
        page.locator('[title="Invocation"]').select_option("2")
        page.locator(".tab.on").filter(has_text="Metrics").click(button="right")
        data = json.loads(download(option("JSON · .json")).read_text())
        assert len(data["invocations"]) == 1 and data["invocations"][0]["id"] == "2"
        assert "record-1" not in str(data) and "Private" not in str(data)
        button("Export metrics").click()
        records = list(csv.DictReader(download(option("Events CSV · .csv")).open()))
        assert (
            len(records) == 2
            and records[0]["id"] == "2"
            and records[-1]["value.width"] == "8"
        )
        button("Export metrics").click()
        viewer, report = offline(download(option("HTML · .html")), 4, 2)
        assert report["scope"] == "Call 2" and len(report["invocations"]) == 1
        viewer.close()
        button("Export metrics").click()
        viewer, report = offline(
            download(option("HTML with chat turn · .html")), 4, 2, True
        )
        assert [part["invocationId"] for part in report["turn"]["parts"]] == ["2"]
        expect(viewer.locator(".export-turn .ut")).to_have_text("Private prompt")
        expect(viewer.locator(".export-turn .md")).to_have_text("Private response")
        viewer.close()
        assert not errors, errors
        print("PASS")
    except Exception:
        print(page.locator("body").inner_text()[-600:], errors)
        raise
    finally:
        browser.close()
