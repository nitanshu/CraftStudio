"""Capybara-style Playwright E2E UI specs verifying real React + TypeScript DOM interactions and zero JS errors."""
import pytest


@pytest.mark.e2e
def test_dashboard_navigation_and_live_panels(browser_page):
    page = browser_page
    page.goto(page._craft_base_url, wait_until="networkidle")
    page.wait_for_selector("#dashTopics")
    page.wait_for_selector("#dashTemplatesGrid")
    page.wait_for_timeout(600)

    nav_labels = page.evaluate(
        "() => Array.from(document.querySelectorAll('#sidebarNav button'))"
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
    page.wait_for_timeout(500)

    assert page.locator("#mydataLiveWrap").count() == 0
    assert page.locator("#mydataVideosWrap").count() == 0
    assert page.locator("#mydataActivitiesWrap").count() == 0

    default_range = page.evaluate("() => window._myDataTimeFilter")
    assert default_range == "24h"

    for rng in ("today", "48h", "7d", "24h"):
        page.click(f"#myDataTimeFilterBar button[data-range='{rng}']")
        assert page.evaluate("() => window._myDataTimeFilter") == rng
        assert page.get_attribute(f"#myDataTimeFilterBar button[data-range='{rng}']", "aria-pressed") == "true"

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
    page.wait_for_selector("#simpleMetaPreviewBox", timeout=45000)

    meta_text = page.locator("#simpleMetaPreviewBox").inner_text()
    assert "Topic: Consistent Hashing Ring" in meta_text
    assert "Hook / Focus: Virtual nodes balance shard traffic" in meta_text
    assert "Length:" in meta_text
    assert page._craft_errors == []


@pytest.mark.e2e
def test_templates_studio_pro_tools_and_projects_views_render_cleanly(browser_page):
    page = browser_page

    # 1. Templates view + compact table + no Saved Custom category
    page.goto(f"{page._craft_base_url}/?view=templates", wait_until="networkidle")
    page.wait_for_selector("#view-templates")
    page.wait_for_selector("#templatesGrid table")
    cat_texts = page.locator("#templateCategoryTabs button").all_inner_texts()
    assert "All" in cat_texts
    assert "Saved Custom" not in cat_texts

    # 2. Studio Pro Script & Prompts + Explainroo conditional controls on Render Studio
    page.goto(f"{page._craft_base_url}/?view=3", wait_until="networkidle")
    page.wait_for_selector("#view-3")
    page.wait_for_selector("#studioInteractiveSpine")
    assert page.locator("#storyModeSelect").count() == 1
    assert page.locator("#scriptLangSelect").count() == 1
    page.click("#studioInteractiveSpine >> text=Visual Engine & Clips")
    page.wait_for_selector("#view-6")
    page.select_option("#renderEngineSelect", "explainroo")
    page.wait_for_selector("#explainrooControlsBar")

    # 3. Critic & Prompt Fixer strictly 2 tabs
    page.goto(f"{page._craft_base_url}/?view=7", wait_until="networkidle")
    page.wait_for_selector("#qaTabCriticBtn")
    page.wait_for_selector("#qaTabFixerBtn")
    page.click("#qaTabFixerBtn")
    page.wait_for_selector("#fixerCustomPrompt")

    # 4. Tools & Settings views
    page.goto(f"{page._craft_base_url}/?view=tools", wait_until="networkidle")
    page.wait_for_selector("#view-tools")
    page.goto(f"{page._craft_base_url}/?view=settings", wait_until="networkidle")
    page.wait_for_selector("#view-settings")

    assert page._craft_errors == []
    assert page._craft_failed_requests == []
