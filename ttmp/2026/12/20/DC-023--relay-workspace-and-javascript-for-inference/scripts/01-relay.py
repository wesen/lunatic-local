"""Use a dedicated local test project. Publishes browser artifacts only."""

import argparse
from tempfile import TemporaryDirectory
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

args = argparse.ArgumentParser()
args.add_argument("--chrome")
args.add_argument("--port", type=int, default=4175)
opt = args.parse_args()
out = Path(__file__).resolve().parents[1] / "various"
out.mkdir(exist_ok=True)
with TemporaryDirectory() as tmp, sync_playwright() as p:
    browser = p.chromium.launch(executable_path=opt.chrome)
    page = browser.new_page(viewport={"width": 1536, "height": 1040})
    errors = []

    def attach(x):
        x.on("pageerror", lambda e: (errors.append(str(e)), print("Page error", e)))
        x.on(
            "console",
            lambda m: (
                print(m.type, m.text[:240]) if m.type in ("error", "warning") else None
            ),
        )

    attach(page)
    page.set_default_timeout(12000)
    page.goto(f"http://127.0.0.1:{opt.port}")
    get = page.locator
    btn = lambda name: page.get_by_role("button", name=name, exact=True)

    def ask(prompt, approve=False):
        ta = get(".comp textarea")
        ta.fill(prompt)
        ta.press("Enter")
        get(".comp button.bad,.tool.ask").first.wait_for()
        if approve:
            b = btn("Run this step")
            b.wait_for()
            print("Approval", get(".tool.ask").inner_text()[:180])
            b.click()
        expect(get("#stt")).to_have_text("idle", timeout=90000)
        print("Answer", get(".msg.agent").last.inner_text()[-500:])
        assert not get(".msg.agent").last.locator(".fail,.tool.err").count()

    def snap(name):
        page.screenshot(path=out / ("dc023-" + name + ".png"), animations="disabled")

    try:
        btn("Settings").click()
        assert get("input[name=max_tokens]").input_value() == "8192"
        btn("Apply").click()
        ask(
            "Use create_artifact once to build an inline HTML counter with a button labeled Count and a span id n starting at 0. Clicking increments the number. Title Counter. Then reply briefly.",
            True,
        )
        frame = page.frame_locator(".artf")
        frame.get_by_role("button", name="Count", exact=True).click()
        expect(frame.locator("#n")).to_have_text("1")
        snap("artifact")
        btn("Auto").click()
        ask(
            "Use run_js to return an object with the number of env.artifacts.list() and the number of env.inference.events('round'). Then show the numbers with show_widget kind stats. Do not create another artifact."
        )
        expect(get(".wg")).to_be_visible()
        snap("run-js")
        get("#scratch").click()
        get(".scratchcode").fill(
            "const rows = env.inference.events('round')\nconsole.log(env.artifacts.list())\nreturn {kind:'chart',title:'Verification',props:{rows,x:'step',ys:['width','matched']}}"
        )
        btn("Run").click()
        expect(get(".evaluation")).to_contain_text("Counter")
        get(".local button").filter(has_text="↗ tile").first.click()
        expect(get(".app .chart")).to_be_visible()
        snap("tile")
        get(".tab.on").filter(has_text="Verification").click(button="right")
        with page.expect_download() as save:
            page.get_by_text("HTML · .html", exact=True).click()
        dest = Path(tmp) / "chart.html"
        save.value.save_as(dest)
        offline = browser.new_page()
        attach(offline)
        offline.goto(dest.as_uri())
        expect(offline.locator(".chart svg")).to_be_visible()
        print("Standalone chart", dest.stat().st_size)
        offline.close()
        page.reload()
        expect(get(".app .chart")).to_be_visible()
        ask(
            "Call read_artifact for Counter now. Then call update_artifact using its ID and the full code with the increment changed to 2. Preserve button Count and span id n. Only report success after update_artifact returns a new version."
        )
        btn("Diff").click()
        snap("diff")
        btn("Preview").click()
        btn("Export…").click()
        with page.expect_download() as save:
            page.get_by_text("HTML · .html", exact=True).click()
        dest = Path(tmp) / "chat.html"
        save.value.save_as(dest)
        offline = browser.new_page()
        attach(offline)
        offline.goto(dest.as_uri())
        offline.get_by_role("button", name="Open", exact=True).last.click()
        f = offline.frame_locator(".artf")
        f.get_by_role("button", name="Count", exact=True).click()
        expect(f.locator("#n")).to_have_text("2")
        print("Standalone chat + artifact", dest.stat().st_size)
        btn("Read-only").click()
        page.get_by_label("Inference mode").select_option(label="TraceFour")
        ask("Use read_file on sum.py. Explain what it currently does in one sentence.")
        expect(get(".msg.agent").last).to_contain_text("read_file")
        expect(get(".msg.agent").last).to_contain_text("TraceFour@")
        btn("Regenerate").last.click()
        expect(get("#stt")).not_to_have_text("idle")
        expect(get("#stt")).to_have_text("idle", timeout=90000)
        btn("Compare").click()
        expect(get(".version")).to_have_count(2)
        btn("Branch").last.click()
        expect(get("#sb .it[data-obj]").filter(has_text="Branch")).to_have_count(1)
        print("Read, regenerate, compare and branch OK")
        assert not errors, errors
        print("PASS")
    except Exception:
        print("View", get("body").inner_text()[-1380:])
        snap("debug")
        raise
    finally:
        browser.close()
