"""Offline interaction test of the exact HTML returned by the model."""
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def test(browser, html, revision, puzzle):
    # An independent opaque origin per artifact. Only inline scripts and styles.
    context = browser.new_context(offline=True, service_workers="block", accept_downloads=False)
    context.route("**/*", lambda route: route.abort())
    page = context.new_page()
    verdict = {"revision": revision, "errors": []}
    page.on("pageerror", lambda e: verdict["errors"].append(str(e)))
    try:
        page.set_content('<iframe width="900" height="900" sandbox="allow-scripts"></iframe>')
        policy = """<meta http-equiv="Content-Security-Policy"
              content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">"""
        page.locator("iframe").evaluate("(f,html) => f.srcdoc = html", policy + html)
        frame = page.frame_locator("iframe")
        cells = frame.locator("[data-i]")
        given, editable = (frame.locator(f'[data-i="{i}"]') for i in (0, 2))
        given.wait_for()
        values = cells.evaluate_all("els => els.map(e => [Number(e.dataset.i), e.innerText.trim()])")
        verdict["puzzle"] = (len(values) == len(puzzle) and
                             dict(values) == {i: c if c != "0" else "" for i, c in enumerate(puzzle)})
        given.click()
        page.keyboard.press("1")
        verdict["locked"] = given.inner_text().strip() == "5"
        # Each digit conflicts in just one way, isolating the validation rules.
        adjacent = frame.locator('[data-i="3"]')
        for trial, cell, digit in [("row", editable, "7"), ("column", adjacent, "4"),
                                   ("box", editable, "6")]:
            cell.click()
            page.keyboard.press(digit)
            verdict[trial] = not cell.inner_text().strip()
        page.keyboard.press("4")
        verdict["keyboard"] = editable.inner_text().strip() == "4"
        page.keyboard.press("Backspace")
        verdict["clear"] = not editable.inner_text().strip()
        if revision == 2:
            frame.locator("#pencil").click()
            editable.click()
            page.keyboard.press("1")
            page.keyboard.press("2")
            frame.locator('[data-i="3"]').click()
            verdict["pencil"] = "".join(editable.inner_text().split()) == "12"
            editable.click()
            page.keyboard.press("1")
            verdict["toggle"] = editable.inner_text().strip() == "2"
    except Exception as exc:
        verdict["errors"].append(str(exc))
    finally:
        context.close()
    verdict["passed"] = not verdict["errors"] and all(v for k, v in verdict.items() if k != "errors")
    return verdict


def main(executable):
    rows = list(map(json.loads, (HERE / "typed/relay.jsonl").read_text().splitlines()))
    calls = [r for r in rows if r["kind"] == "call"]
    tools = [t for r in calls for t in r["tools"] if t["name"] in ("create_artifact", "update_artifact")]
    prompt = calls[0]["body"]["messages"][-1]["content"]
    puzzle = next(t for t in prompt.split() if t.isdigit() and len(t) == 81)
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=executable, chromium_sandbox=True, env={}) as browser:
            print(json.dumps(dict(browser=browser.version)))
            for i, tool in enumerate(tools, 1):
                print(json.dumps(test(browser, tool["arguments"]["code"], i, puzzle)), flush=True)
    if [tool["name"] for tool in tools] != ["create_artifact", "update_artifact"]:
        raise ValueError("expected two artifact versions")


if __name__ == "__main__":
    main(sys.argv[1])
