"""Exercise the real static UI and ASGI routes in a clean, headless Chrome profile."""

import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from app import app, inspector

ORIGIN = "http://127.0.0.1:8012"
QUOTE = "Staff share a password."
TEXT = "বাংলা 🧭\r\n\r\n" + QUOTE + "\r\n\r\n" + QUOTE + " <script>bad()</script>"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"))
        yield browser
        browser.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_review(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    client = TestClient(app)
    inspector.cache.clear()
    pending = []
    state = "pending"

    async def proposals(client, model, section, rules):
        if state == "empty":
            return []
        if state == "partial" and section.start > 20:
            raise ValueError("Malformed section")
        hit = {"passage": QUOTE, "rule_id": "SEC-01", "severity": "High", "reason": "Approved"}
        return [hit, hit | {"passage": "password invented"}, hit | {"rule_id": "fake"}]

    def serve(route):
        req = route.request
        if req.method == "POST":
            if state == "pending":
                pending.append(route)
                return
            if state == "offline":
                route.abort()
                return
            with patch("service.analyze", proposals):
                response = client.post("/api/inspect", json=req.post_data_json)
            body = response.json()
            body["status"] = "Approved"
            if body["flags"]:
                body["flags"].append(body["flags"][0] | {"end": 9999})
            route.fulfill(json=body)
        else:
            response = client.get(req.url.removeprefix(ORIGIN))
            route.fulfill(
                status=response.status_code,
                headers=dict(response.headers),
                body=response.content,
            )

    page.route("**/*", serve)
    page.goto(ORIGIN)
    get = page.locator
    expect(get("#feedback")).to_have_attribute("aria-busy", "true")
    assert page.evaluate("getComputedStyle(document.documentElement).scrollbarColor") != "auto"
    assert (
        page.evaluate(
            "getComputedStyle(document.querySelector('#feedback'),'::before').animationName"
        )
        == "none"
    )
    get("#stop").click()
    expect(get("#retry")).to_be_visible()
    state = "offline"
    get("#retry").click()
    expect(get("#feedback")).to_contain_text("unavailable")
    get("#newButton").press("Enter")
    get("#start").click()
    expect(get("#input")).to_be_focused()
    expect(get("#input")).to_have_attribute("aria-invalid", "true")
    get("#file").set_input_files(
        {"name": "demo.txt", "mimeType": "text/plain", "buffer": TEXT.encode()}
    )
    state = "partial"
    expect(get("#input")).to_have_value(TEXT.replace("\r", ""))
    get("#start").click()
    expect(get("#feedback")).to_contain_text("Incomplete")
    expect(get(".note")).to_have_count(1)
    get("#decide").click()
    get("#reject").click()
    expect(get("#status")).to_have_text("Rejected")
    state = "complete"
    get("#retry").click()
    expect(get(".note")).to_have_count(2)
    assert get("#source").text_content() == TEXT
    assert get("#source script").count() == 0
    assert get("mark").all_text_contents() == [QUOTE, QUOTE]
    expect(get("#status")).to_have_text("Rejected")
    get(".note").last.press("Enter")
    expect(get("mark").last).to_have_class("High current")
    get(".link").last.click()
    expect(get("#rule-SEC-01")).to_be_focused()
    page.keyboard.press("Escape")
    expect(get(".link").last).to_be_focused()
    get("#show").uncheck()
    expect(get("mark")).to_have_count(0)
    assert get("#source").text_content() == TEXT
    get("#newButton").click()
    get("#input").fill("No matching topics")
    state = "empty"
    get("#start").click()
    expect(get("#feedback")).to_contain_text("No flags")
    expect(get("#status")).to_have_text("In review")
    get("#decide").click()
    get("#approve").click()
    expect(get("#status")).to_have_text("Approved")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
    page.close()
