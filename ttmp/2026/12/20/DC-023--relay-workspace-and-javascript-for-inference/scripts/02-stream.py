"""Reproduce a long Qwen tool call on a private Relay QA project."""

import argparse
from pathlib import Path
from time import monotonic
from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=4175)
parser.add_argument("--chrome")
opts = parser.parse_args()
out = Path(__file__).resolve().parents[1] / "various"
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=opts.chrome)
    page = browser.new_page(viewport={"width": 1536, "height": 1040})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{opts.port}")

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def snap(name):
        page.screenshot(path=out / ("dc023-" + name + ".png"), animations="disabled")

    def measure():
        return page.evaluate(
            """() => {
          const src=document.querySelector('.tool.input pre.src');
          const turn=Workbench.current()?.invocations[0];
          return {chars:src?.textContent.length,lines:src?.textContent.split('\\n').length,events:turn?.events.length,done:!!turn?.complete,frames:document.querySelectorAll('.artf').length,visibleTail:src && Math.ceil(src.scrollTop+src.clientHeight)>=src.scrollHeight};
        }"""
        )

    try:
        page.get_by_label("Inference mode").select_option(label="Trace")
        button("Settings").click()
        # The reported game used 5,367 output tokens in the first invocation.
        assert page.locator("input[name=max_tokens]").input_value() == "8192"
        button("Apply").click()
        ta = page.locator(".comp textarea")
        ta.fill("make a little sudoku game")
        start = monotonic()
        ta.press("Enter")
        page.locator(".tool.input pre.src").filter(has_text="<html").wait_for()
        print("HTML", round(monotonic() - start, 2), measure())
        while not page.locator(".tool.input pre.src").evaluate("el=>el.scrollTop>0"):
            page.wait_for_timeout(100)
        a = measure()
        print("Code", round(monotonic() - start, 2), a)
        assert not a["done"] and not a["frames"] and a["visibleTail"]
        snap("live-code")
        button("≡ Events").click()
        page.locator(".ev").filter(has_text="tool.delta").last.wait_for()
        while measure()["events"] <= a["events"] and not measure()["done"]:
            page.wait_for_timeout(100)
        b = measure()
        print("Trace", round(monotonic() - start, 2), b)
        assert b["chars"] > a["chars"] and not b["done"] and not b["frames"]
        snap("live-events")
        button("Run this step").first.wait_for(timeout=120000)
        assert not page.locator(".artf").count()
        completed = page.evaluate(
            """() => {
          const a = Workbench.current(), i = a.invocations[0], r = i.results[0];
          return {events:i.events.length, output:i.complete.usage.completion_tokens, lost:r.lost, dropped:r.dropped, overwritten:r.overwritten, ready:a.parts.filter(p=>p.state==='ask').length, last: Array.from(document.querySelectorAll('.ev b')).slice(-5).map(e=>e.textContent)};
        }"""
        )
        print("Approval", round(monotonic() - start, 2), completed)
        assert (
            completed["ready"] == 1
            and not completed["lost"]
            and not completed["overwritten"]
        )
        expect(
            page.locator(".ev").filter(has_text="inference.complete").last
        ).to_be_visible()
        button("Run this step").first.click()
        expect(page.locator(".artf")).to_be_visible(timeout=15000)
        expect(page.locator("#stt")).to_have_text("idle", timeout=90000)
        game = page.frame_locator(".artf").locator("body")
        expect(game).to_contain_text("Sudoku", ignore_case=True)
        game.evaluate("b=>b.dataset.testMounted='yes'")
        button("Metrics").first.click()
        button("Results").first.click()
        details = (
            page.locator(".inspectBody details")
            .filter(has_text="Usage & GPU execution")
            .first
        )
        details.locator("summary").click()
        yaml = details.locator("pre.yaml")
        expect(yaml).to_contain_text("execution:")
        expect(yaml.locator(".tk").filter(has_text="execution")).to_be_visible()
        expect(yaml.locator(".tn").first).to_be_visible()
        assert not yaml.inner_text().lstrip().startswith("{")
        yaml.scroll_into_view_if_needed()
        expect(game).to_have_attribute("data-test-mounted", "yes")
        snap("results-yaml")
        assert not errors, errors
        print("PASS")
    except Exception:
        print("Errors", errors)
        print(page.locator("body").inner_text()[-550:])
        snap("debug-stream")
        raise
    finally:
        browser.close()
