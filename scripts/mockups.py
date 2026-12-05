#!/usr/bin/env python3
"""Render docs/hero.png, docs/steps.png and assets/social.png. Needs Playwright + Chromium."""
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = {"hero": "docs/hero.png", "steps": "docs/steps.png", "social": "assets/social.png"}

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 1200})
    page.goto("file://" + os.path.join(ROOT, "scripts/mockups/mockup.html"), wait_until="networkidle")
    for name, path in OUT.items():
        page.locator("#" + name).screenshot(path=os.path.join(ROOT, path))
    browser.close()
