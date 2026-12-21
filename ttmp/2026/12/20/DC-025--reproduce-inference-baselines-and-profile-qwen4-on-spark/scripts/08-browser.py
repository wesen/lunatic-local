"""Offline interaction test of the exact HTML returned by the model."""
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def test(browser, html, revision, puzzle):
    # An independent opaque origin per artifact. Only inline scripts and styles.
    context = browser.new_context(offline=True, accept_downloads=False, viewport={"width": 1000, "height": 1000})
    context.route("**/*", lambda route: route.abort())
    page = context.new_page()
    verdict = {"revision": revision, "errors": []}
    page.on("pageerror", lambda e: verdict["errors"].append(str(e)))
    try:
        policy = """<meta http-equiv="Content-Security-Policy"
              content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">"""
        page.set_content(policy + '<iframe width="900" height="900" sandbox="allow-scripts"></iframe>')
        page.locator("iframe").evaluate("(f,html) => f.srcdoc = html", html)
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
            # Test an independent empty cell. A failed Backspace above
            # must not make the pencil test start on a filled cell.
            adjacent.click()
            page.keyboard.press("2")
            page.keyboard.press("6")
            frame.locator('[data-i="5"]').click()
            verdict["pencil"] = "".join(adjacent.inner_text().split()) == "26"
            adjacent.click()
            page.keyboard.press("2")
            verdict["toggle"] = adjacent.inner_text().strip() == "6"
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
