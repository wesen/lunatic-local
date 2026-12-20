"""Exercise a public counting prompt with opt-in token capture and offline export."""

import argparse
from tempfile import TemporaryDirectory
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=4174)
parser.add_argument("--chrome")
args = parser.parse_args()
with TemporaryDirectory() as tmp, sync_playwright() as p:
    browser = p.chromium.launch(executable_path=args.chrome)
    page = browser.new_page(viewport={"width": 1280, "height": 1040})
    page.goto(f"http://127.0.0.1:{args.port}")
    page.get_by_label("Inference mode").select_option(label="TraceTokens")
    page.get_by_role("button", name="Read-only", exact=True).click()
    ta = page.locator(".comp textarea")
    text = "Reply with the first 25 positive integers in English, separated by commas. No tools."
    ta.fill(text)
    ta.press("Enter")
    expect(page.locator(".msg.agent .mf")).to_be_visible(timeout=60000)
    page.get_by_role("button", name="Export metrics", exact=True).click()
    with page.expect_download() as download:
        page.get_by_text("HTML with chat turn · .html", exact=True).click()
    path = Path(tmp) / "metrics.html"
    download.value.save_as(path)
    view = browser.new_page(viewport={"width": 1160, "height": 1050})
    view.context.set_offline(True)
    view.goto(path.as_uri())
    expect(view.locator(".export-turn .ut")).to_have_text(text)
    expect(view.locator(".export-turn .md")).to_be_visible()
    call = view.evaluate("window.__relay.DATA.metrics.invocations[0]")
    tokens = [e["value"] for e in call["events"] if e["hook"] == "delivery_id"]
    rounds = [e["value"] for e in call["events"] if e["hook"] == "round_end"]
    assert len(tokens) == call["complete"]["usage"]["completion_tokens"]
    assert all(t["index"] == i for i, t in enumerate(tokens))
    assert rounds and rounds[0]["first"] == 1
    assert all(
        a["first"] + a["callbacks"] == b["first"] for a, b in zip(rounds, rounds[1:])
    )
    view.locator(".deliveries summary").first.click()
    cells = view.locator(".deliveries tbody code")
    expect(cells.first).to_be_visible()
    actual = [[int(n) for n in s.split()] for s in cells.all_inner_texts()]
    ids = [t["token_id"] for t in tokens]
    assert actual == [[ids[0]]] + [
        ids[r["first"] : r["first"] + r["callbacks"]]
        for r in rounds
        if r["first"] < len(ids)
    ]
    print(
        "PASS",
        len(ids),
        "IDs and",
        len(rounds),
        "rounds in",
        path.stat().st_size,
        "bytes",
    )
    view.locator(".deliveries").scroll_into_view_if_needed()
    view.screenshot(
        path=Path(__file__).resolve().parents[1] / "various" / "dc023-token-report.png"
    )
    browser.close()
