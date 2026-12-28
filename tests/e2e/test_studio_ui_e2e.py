"""Capybara-style Playwright E2E UI specs verifying real DOM interactions and zero JS errors."""
import pytest


@pytest.mark.e2e
def test_dashboard_navigation_and_live_panels(browser_page):
    page = browser_page
    page.goto(page._craft_base_url, wait_until="networkidle")
    page.wait_for_selector("#dashTopics")
    page.wait_for_timeout(800)

    nav_labels = page.evaluate(
        "() => Array.from(document.querySelectorAll('#sidebarNav button, aside nav button'))"
        ".map(b => b.innerText.replace(/\\s+/g, ' ').trim()).filter(Boolean)"
    )
    assert nav_labels[:3] == ["Home", "Instant Video", "Studio Pro"], nav_labels
    assert page.locator("#dashTemplatesGrid > *").count() == 4
    assert page.locator("#dashTopics > *").count() >= 1
    assert page._craft_errors == []
    assert page._craft_failed_requests == []


@pytest.mark.e2e
def test_my_data_time_filters_and_removed_sections(browser_page):
    page = browser_page
    page.goto(f"{page._craft_base_url}/?view=mydata", wait_until="networkidle")
    page.wait_for_selector("#myDataTimeFilterBar")
    page.wait_for_timeout(600)

    assert page.locator("#mydataLiveWrap").count() == 0
    assert page.locator("#mydataVideosWrap").count() == 0
    assert page.locator("#mydataActivitiesWrap").count() == 0

    default_range = page.evaluate("() => _myDataTimeFilter")
    assert default_range == "24h"

    for rng in ("today", "48h", "7d", "24h"):
        page.click(f"#myDataTimeFilterBar button[data-range='{rng}']")
        assert page.evaluate("() => _myDataTimeFilter") == rng

    assert page._craft_errors == []


@pytest.mark.e2e
def test_instant_video_draft_includes_topic_hook_and_length(browser_page):
    page = browser_page
    page.goto(f"{page._craft_base_url}/?view=simple", wait_until="networkidle")
    page.fill("#simpleTopicInput", "Consistent Hashing Ring")
    page.fill("#simpleAngleInput", "Virtual nodes balance shard traffic")
    page.fill("#simpleContentInput", "Nodes sit on a hash ring. Virtual nodes avoid hotspots.")
    page.click("#simpleTab-source")
    page.click("#simpleDraftBtn")
    page.wait_for_selector("#simpleMetaPreviewBox:not(.hidden)", timeout=45000)

    meta_text = page.locator("#simpleMetaPreviewBox").inner_text()
    assert "Topic: Consistent Hashing Ring" in meta_text
    assert "Hook / Focus: Virtual nodes balance shard traffic" in meta_text
    assert "Length:" in meta_text
    assert page._craft_errors == []
