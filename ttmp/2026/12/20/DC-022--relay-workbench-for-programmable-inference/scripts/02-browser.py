"""Exercise the real workbench against a COPY of programs/ and example/ only."""

import argparse
import hashlib
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

arg = argparse.ArgumentParser()
arg.add_argument("fixture", type=Path)
arg.add_argument("--chrome")
args = arg.parse_args()
out = Path(__file__).resolve().parents[1] / "various"
out.mkdir(exist_ok=True)
base = "http://127.0.0.1:4174"
trace = args.fixture / "programs/trace.inference"
demo = args.fixture / "project/sum.py"
original = trace.read_text()
example = demo.read_text()
assert "return a - b" in example and "emit round" in original


def replace(src):
    other = trace.with_suffix(".tmp")
    other.write_text(src)
    other.replace(trace)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=args.chrome)
    page = browser.new_page(viewport={"width": 1512, "height": 1080})
    page.set_default_timeout(20000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console", lambda m: print(m.type, m.text[:300]) if m.type == "error" else None
    )
    state = page.request.get(base + "/api/state").json()
    assert (
        state["projectId"]
        == hashlib.sha256(str(demo.parent.resolve()).encode()).hexdigest()
    )
    assert sorted(page.request.get(base + "/api/files").json()) == [
        "sum.py",
        "test_sum.py",
    ]
    page.goto(base)
    get = page.locator
    button = lambda t: page.get_by_role("button", name=t, exact=True)
    mode = page.get_by_label("Inference mode")
    title = lambda t: page.get_by_title(t, exact=True)

    def snap(name):
        page.screenshot(path=out / ("dc022-" + name + ".png"), animations="disabled")

    def wait_live(previous):
        expect(get(".pin")).not_to_have_text(previous, timeout=15000)
        print("Published", get(".pin").inner_text())

    def answer():
        return page.evaluate(
            "JSON.parse(localStorage[Object.keys(localStorage).find(k=>k.startsWith('relay.history.'))])[0].turns.at(-1).answers.at(-1)"
        )

    try:
        mode.select_option(label="Trace")
        expect(get(".statusbar")).to_contain_text("Trace@")
        before = get(".pin").inner_text()
        page.get_by_label("Chat message").fill(
            "Read sum.py, fix the subtraction bug using edit_file, run python3 -m unittest, then summarize in one sentence."
        )
        title("Send").click()
        button("Approve").wait_for()
        print("Initial", before, get(".tool.ask").inner_text())
        replace(original.replace("elapsed: r.elapsed_us", "duration: r.elapsed_us"))
        wait_live(before)
        expect(get(".cm-content")).to_contain_text("duration:")
        for step in range(8):
            get(".tool.ask,button[title=Send]").first.wait_for()
            if title("Send").count():
                break
            text = get(".tool.ask").inner_text()
            print("proposal", text)
            assert any(
                name in text
                for name in ["read_file", "edit_file", "list_files", "run_command"]
            )
            if "edit_file" in text:
                assert (
                    get(".tool.ask code").inner_text() == "sum.py"
                    and "return a + b" in text
                )
                snap("approval")
            if "run_command" in text:
                assert get(".tool.ask code").inner_text() == "python3 -m unittest"
            pending = button("Approve").element_handle()
            pending.click()
            pending.wait_for_element_state("hidden")
        title("Send").wait_for()
        a = answer()
        print("Answer", a["mode"], a["status"], "calls", len(a["invocations"]))
        print("Final call", a["invocations"][-1]["complete"])
        print("Result", a["invocations"][-1]["results"])
        print("Text", get("main").inner_text()[-700:])
        assert a["mode"].endswith(before.split("@")[-1])
        assert a["status"] == "done" and "return a + b" in demo.read_text()
        assert any("OK" in p.get("output", "") for p in a["parts"])
        expect(get(".chart svg").first).to_be_visible()
        snap("complete")
        page.reload()
        expect(get(".chart svg").first).to_be_visible()
        assert all(i["start"]["mode"]["ref"] == a["mode"] for i in a["invocations"])
        button("New chat").click()
        title("Tool permission").select_option("read")
        page.get_by_label("Chat message").fill(
            "Use show_widget once. kind stats, title Test cases, props items with one item label Passed value 2. Then confirm in three words."
        )
        title("Send").click()
        expect(get(".tool .stat")).to_be_visible()
        title("Send").wait_for()
        b = answer()
        assert b["mode"] != a["mode"]
        mode.select_option(label="TraceFour")
        button("Regenerate").click()
        title("Send").wait_for()
        assert answer()["mode"].startswith("TraceFour@")
        button("Compare").click()
        expect(get(".compare article")).to_have_count(2)
        expect(get(".compare .tool .stat")).to_have_count(2)
        snap("compare")
        evidence = []
        for row in [a, b, answer()]:
            calls = row["invocations"]
            evidence.append(
                dict(
                    mode=row["mode"],
                    permission=row["permission"],
                    settings=row["settings"],
                    tools=[p["name"] for p in row["parts"] if p["t"] == "tool"],
                    events=sum(len(i["events"]) for i in calls),
                    widths=sorted(
                        set(e["value"]["width"] for i in calls for e in i["events"])
                    ),
                    completions=[i["complete"] for i in calls],
                    matched=sum(
                        r["value"]["accepted"]
                        for i in calls
                        for r in i["results"]
                        if r["program"] == "RoundTrace"
                    ),
                    evaluated=sum(
                        r["value"]["evaluated"]
                        for i in calls
                        for r in i["results"]
                        if r["program"] == "RoundTrace"
                    ),
                )
            )
        (out / "browser-measurements.json").write_text(
            json.dumps(evidence, indent=2) + "\n"
        )
        button("Single").click()
        button("Branch").click()
        expect(get("nav").first.locator("button")).to_have_count(3)
        page.get_by_role("button", name="Events").click()
        get(".inspect details").first.locator("summary").click()
        snap("events")
        button("Results").click()
        expect(get(".inspect details").first).to_be_visible()
        title("Edit instrumentation widgets").click()
        cfg = page.get_by_label("Widget definitions")
        cfg.fill(
            json.dumps(
                [
                    {
                        "title": "Custom trace",
                        "kind": "table",
                        "props": {
                            "columns": ["step", "width", "matched"],
                            "rows": "$events.round",
                        },
                    }
                ]
            )
        )
        button("Apply widgets").click()
        expect(get(".inspect .rt")).to_be_visible()
        print("Custom table", get(".rt").first.inner_text()[:90])
        snap("widgets")
        title("Edit instrumentation widgets").click()
        button("Restore defaults").click()
        button("Apply widgets").click()
        replace(original + "\nprogram Bad { on missing(x) { } }")
        expect(get(".error").first).to_contain_text("last good")
        snap("invalid")
        button("Restore").click()
        expect(get(".error")).to_have_count(0)
        get(".cm-content").click()
        page.keyboard.press("Control+Home")
        page.keyboard.type("// pending edit")
        replace(original)
        expect(get(".error").first).to_contain_text("File changed")
        title("Compare source").click()
        expect(get(".program .diff")).to_contain_text("pending edit")
        button("Reload").click()
        expect(get(".error")).to_have_count(0)
        mode.select_option(label="FastCode")
        expect(get(".statusbar input")).to_have_count(2)
        mode.select_option(label="Trace")
        get(".cm-content").click()
        page.keyboard.press("Control+Home")
        page.keyboard.type("// saved from Chromium")
        page.keyboard.press("Control+s")
        expect(button("Publish")).to_be_disabled()
        assert trace.read_text().startswith("// saved from Chromium")
        print("Save and reload OK")
        title("Pin this revision").click()
        reference = get(".pin").inner_text()
        replace(original.replace("elapsed: r.elapsed_us", "duration: r.elapsed_us"))
        expect(get(".cm-content")).to_contain_text("duration:")
        assert get(".pin").inner_text() == reference
        title("Follow latest").click()
        expect(get(".pin")).not_to_contain_text(reference.split("@")[-1])
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.body.scrollWidth") <= 390
        print("Pin and mobile layout OK")
        assert not errors, errors
    except Exception:
        print("Errors", errors[:5], page.locator("body").inner_text()[:1600])
        snap("debug")
        raise
    finally:
        replace(original)
        demo.write_text(example)
        browser.close()
