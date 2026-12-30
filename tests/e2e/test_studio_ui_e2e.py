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
        ".map(b => b.innerText.replace(/\\s+/g, ' ').replace(/\\s+\\d+$/, '').trim()).filter(Boolean)"
    )
    assert nav_labels == ["Home", "Create Video", "Templates", "Pipeline", "Tools", "Library", "My Activities", "Settings"], nav_labels
    assert page.locator("#dashTemplatesGrid > *").count() == 4
    assert page.locator("#dashTopics > *").count() >= 1
    assert page.locator("#btnSyncYoutube").count() == 1
    assert page.locator("#btnSyncHeroYoutube").count() == 1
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
    assert page.input_value("#studioEditorTopBar #loadSavedProjectSelect") == ""
    assert page.locator("#studioTopicQuickSelect").count() == 0
    assert page.locator('[data-testid="activeTemplateTechBar"]').count() == 0
    assert page.locator("#btnEntireScriptMode").is_visible()
    page.click("#btnEntireScriptMode")
    page.wait_for_selector("#entireScriptTextarea", timeout=3000)
    page.click("#btnSceneBySceneMode")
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

    # 4. Tools & Settings integrations
    page.goto(f"{page._craft_base_url}/?view=templates", wait_until="domcontentloaded")
    page.wait_for_selector("#templateCategoryTabs")
    assert "Three.js 3D" not in page.inner_text("#templateCategoryTabs")

    page.goto(f"{page._craft_base_url}/?view=simple", wait_until="domcontentloaded")
    page.wait_for_selector("#simpleEngineSelect")
    simple_opts = page.inner_text("#simpleEngineSelect")
    assert "explainer3d" not in simple_opts and "ComfyUI" not in simple_opts

    page.goto(f"{page._craft_base_url}/?view=6", wait_until="domcontentloaded")
    page.wait_for_selector("#renderEngineSelect")
    render_opts = page.inner_text("#renderEngineSelect")
    assert "explainer3d" not in render_opts and "ComfyUI" not in render_opts

    page.goto(f"{page._craft_base_url}/?view=tools", wait_until="networkidle")
    page.wait_for_selector("#view-tools")
    page.goto(f"{page._craft_base_url}/?view=settings", wait_until="networkidle")
    page.wait_for_selector("#view-settings")

    assert page._craft_errors == []
    assert page._craft_failed_requests == []


@pytest.mark.e2e
def test_light_and_dark_theme_all_pages_contrast_and_layout(browser_page):
    """Audit every route, sub-tab, and modal in both Light and Dark mode for overflow, dark controls, and text contrast."""
    page = browser_page
    views = [
        "dashboard", "simple", "jobs", "templates", "analyzer",
        "tools", "projects", "mydata", "activities", "settings",
        "1", "3", "5", "6", "7", "8", "retention", "seo", "thumbs",
    ]

    js_audit = """
    () => {
      const isDark = document.documentElement.classList.contains('dark');
      function oklchToRgb(l, c, hDeg, a = 1) {
        const h = (hDeg * Math.PI) / 180;
        const oa = c * Math.cos(h);
        const ob = c * Math.sin(h);
        const l_ = l + 0.3963377774 * oa + 0.2158037573 * ob;
        const m_ = l - 0.1055613458 * oa - 0.0638541728 * ob;
        const s_ = l - 0.0894841775 * oa - 1.2914855480 * ob;
        const l3 = l_ * l_ * l_;
        const m3 = m_ * m_ * m_;
        const s3 = s_ * s_ * s_;
        const toSrgb = (x) => {
          const v = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(Math.max(0, x), 1 / 2.4) - 0.055;
          return Math.max(0, Math.min(255, Math.round(v * 255)));
        };
        const r = toSrgb(+4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3);
        const g = toSrgb(-1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3);
        const b = toSrgb(-0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3);
        return [r, g, b, a];
      }
      function toRgba(cssColor) {
        if (!cssColor || cssColor === 'transparent' || cssColor === 'rgba(0, 0, 0, 0)') return null;
        const om = cssColor.match(/^oklch\\(([\\d.]+)\\s+([\\d.]+)\\s+([\\d.]+)(?:\\s*\\/\\s*([\\d.%]+))?\\)$/);
        if (om) {
          let a = 1;
          if (om[4]) a = om[4].endsWith('%') ? parseFloat(om[4]) / 100 : parseFloat(om[4]);
          return oklchToRgb(parseFloat(om[1]), parseFloat(om[2]), parseFloat(om[3]), a);
        }
        const m = cssColor.match(/^rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
        if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
        return null;
      }
      function lum([r, g, b]) {
        const f = c => {
          c /= 255;
          return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
        };
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
      }
      function effBg(el) {
        let cur = el;
        while (cur && cur.nodeType === 1) {
          const cs = getComputedStyle(cur);
          if (cs.backgroundImage && cs.backgroundImage.includes('gradient')) {
            const gm = cs.backgroundImage.match(/(?:oklch|rgba?)\\([^)]+\\)/);
            const gcol = gm ? toRgba(gm[0]) : null;
            if (gcol) return gcol;
          }
          const bg = toRgba(cs.backgroundColor);
          if (bg && bg[3] > 0.75) return bg;
          cur = cur.parentElement;
        }
        return isDark ? [7, 8, 12, 1] : [248, 250, 252, 1];
      }

      const issues = [];
      const overflow = document.documentElement.scrollWidth - window.innerWidth;
      if (overflow > 4) issues.push({ type: 'overflow', px: overflow });

      const newVideoBtn = Array.from(document.querySelectorAll('header button')).find(b => b.innerText.includes('New Video'));
      if (newVideoBtn) {
        const nr = newVideoBtn.getBoundingClientRect();
        if (nr.right > window.innerWidth + 1) issues.push({ type: 'header-clipped', right: nr.right, vw: window.innerWidth });
      }

      const els = document.querySelectorAll('h1,h2,h3,button,a,select,input,textarea,label,summary,th,td,span,strong,p');
      for (const el of els) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        const cs = getComputedStyle(el);
        if (cs.visibility === 'hidden' || cs.display === 'none' || Number(cs.opacity) < 0.2) continue;
        if (el.closest('video') || el.tagName === 'OPTION') continue;
        const hasDirectText = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim().length > 0)
          || ['SELECT', 'INPUT', 'TEXTAREA'].includes(el.tagName);
        if (!hasDirectText) continue;

        const fg = toRgba(cs.color);
        const bg = effBg(el);
        if (!fg || !bg) continue;
        const l1 = Math.max(lum(fg), lum(bg));
        const l2 = Math.min(lum(fg), lum(bg));
        const ratio = (l1 + 0.05) / (l2 + 0.05);

        if (!isDark && ['SELECT', 'INPUT', 'TEXTAREA'].includes(el.tagName) && lum(bg) < 0.15) {
          issues.push({ type: 'dark-input-in-light', tag: el.tagName, id: el.id, bg: cs.backgroundColor });
        }
        if (ratio < 2.8) {
          issues.push({
            type: 'low-contrast',
            ratio: Number(ratio.toFixed(2)),
            tag: el.tagName,
            id: el.id,
            text: (el.innerText || el.value || '').trim().slice(0, 40),
            fg: cs.color,
            bg: `rgb(${bg[0]},${bg[1]},${bg[2]})`,
          });
        }
      }
      return issues;
    }
    """

    page.goto(f"{page._craft_base_url}/?view=dashboard", wait_until="domcontentloaded")
    page.wait_for_selector("#panelTitle")

    all_issues = []
    # Verify default theme is Light and header switcher toggles cleanly
    assert not page.evaluate("() => document.documentElement.classList.contains('dark')")
    for mode in ("light", "dark"):
        page.click("#btnThemeDark" if mode == "dark" else "#btnThemeLight")
        page.wait_for_timeout(120)
        for v in views:
            page.goto(f"{page._craft_base_url}/?view={v}", wait_until="domcontentloaded")
            page.wait_for_selector("#panelTitle")
            page.wait_for_timeout(200)
            issues = page.evaluate(js_audit)
            if issues:
                all_issues.append((mode, v, issues))
    assert not all_issues, f"UI visual issues detected: {all_issues}"

    # Also verify interactive sub-tabs & modals in Light Mode
    page.click("#btnThemeLight")
    page.goto(f"{page._craft_base_url}/?view=7", wait_until="domcontentloaded")
    page.wait_for_selector("#qaTabFixerBtn")
    page.click("#qaTabFixerBtn")
    page.wait_for_selector("#fixerCustomPrompt")
    page.wait_for_timeout(200)
    assert not page.evaluate(js_audit)

    page.click("#btnCreateProjectHeader")
    page.wait_for_selector("#cpNameInput")
    assert not page.evaluate(js_audit)

    assert page._craft_errors == []
    assert page._craft_failed_requests == []


@pytest.mark.e2e
def test_smart_advisor_style_picker_and_engine_filters(browser_page):
    """Verify Smart Prompt Advisor, Style Picker Modal, and By-Engine Templates filters work without errors."""
    page = browser_page
    page.goto(f"{page._craft_base_url}/?view=dashboard", wait_until="domcontentloaded")
    page.wait_for_selector("#bentoPromptInput")
    page.click("#btnThemeLight")

    # Clicking Recommend with empty topic shows crisp white toast & View in Modal opens clean Issue Modal
    page.click('[data-testid="smartAdvisorBtn"]')
    page.wait_for_selector('#toastStack [data-toast-type="warning"]', timeout=5000)
    toast_bg = page.evaluate(
        "() => getComputedStyle(document.querySelector('#toastStack [data-toast-type=\"warning\"]')).backgroundColor"
    )
    assert toast_bg == "rgb(255, 255, 255)", f"Expected white toast in light mode, got {toast_bg}"
    page.click('#toastStack button:has-text("View in Modal")')
    page.wait_for_selector("#appModal", timeout=5000)
    modal_bg = page.evaluate(
        "() => getComputedStyle(document.querySelector('#appModal > div')).backgroundColor"
    )
    assert modal_bg == "rgb(255, 255, 255)", f"Expected white modal in light mode, got {modal_bg}"
    page.click("#appModalConfirm")

    assert page.locator("#activeSlugBadge").count() == 0
    page.click('#sidebarNav button:has-text("Pipeline")')
    page.wait_for_selector("#view-jobs", timeout=5000)
    if page.locator("#autopilotRunSelect").count() > 0:
        assert page.input_value("#autopilotRunSelect") == ""
    page.click('#sidebarNav button:has-text("My Activities")')
    page.wait_for_selector("#view-activities #activitiesTable", timeout=5000)
    assert page.locator("#activeSlugBadge").count() == 0
    page.goto(f"{page._craft_base_url}/?view=3", wait_until="domcontentloaded")
    page.wait_for_selector("#panelTitle")
    assert page.locator("#activeSlugBadge").count() == 0
    page.goto(f"{page._craft_base_url}/?view=dashboard", wait_until="domcontentloaded")
    page.wait_for_selector("#bentoPromptInput")
    assert page.locator("#bentoActiveTplPill").count() == 0
    assert page.locator("#bentoPromptSlides").is_visible()
    assert "Clone Style" not in page.inner_text("#view-dashboard")

    page.fill("#bentoPromptInput", "three people talking to each other about politics and then one got beaten")
    page.click('[data-testid="smartAdvisorBtn"]')
    page.wait_for_selector('[data-testid="smartAdvisorResults"]', timeout=8000)
    assert "fal.ai AI" in page.inner_text('[data-testid="smartAdvisorResults"]')

    # Clicking Visual Styles navigates directly to visual Templates workspace
    page.click('button:has-text("Visual Styles")')
    page.wait_for_selector("#view-templates", timeout=8000)
    page.wait_for_selector("#templateEngineFilterBar")
    page.wait_for_selector("#templatesGrid tbody tr", timeout=8000)
    assert page.locator("#templatesGrid tbody tr img").count() >= 1
    page.click('#templateEngineFilterBar button:has-text("Revideo TS")')
    page.wait_for_timeout(150)
    assert "Created by Revideo TS" in page.inner_text("#templatesGrid")

    # Verify Actions dropdown exposes Convert Ratio -> 9:16 and Discard, and Convert navigates to Ratio Converter
    page.click('#templatesGrid [data-testid="tplActionsDropdownBtn"]')
    page.wait_for_selector('[data-testid="tplActionsMenu"]', timeout=4000)
    menu_txt = page.inner_text('[data-testid="tplActionsMenu"]')
    assert "Convert Ratio → 9:16" in menu_txt
    assert "Re-Generate in 9:16" in menu_txt
    assert "Discard" in menu_txt
    page.click('[data-testid="tplActionsMenu"] button:has-text("Convert Ratio")')
    page.wait_for_selector('[data-testid="ratioConverterHandoffBanner"]', timeout=5000)
    assert page.input_value("#ratioConverterTargetSelect") == "9:16"
    tools_text = page.inner_text("#view-tools")
    assert "/projects/" not in tools_text
    assert "Choose File for Captions" in tools_text
    assert page.locator("#btnChooseCaptionFile").is_visible()
    assert page.locator("#btnChooseConvertFile").is_visible()
    assert page.locator("#btnRebuildNativeShort").is_visible()
    assert page.locator("#toolsOutputsGallery").is_visible()

    # Verify Create Video opens unified mode tabs (Quick Video | Pro Editor | Video Analyzer)
    page.click('#sidebarNav button:has-text("Create Video")')
    page.wait_for_selector("#createHubSubNav", timeout=5000)
    sub_tabs = page.inner_text("#createHubSubNav")
    for expected_tab in ("Quick Video", "Pro Editor", "Video Analyzer"):
        assert expected_tab in sub_tabs
    assert "3D Studio" not in sub_tabs

    # Verify Suggested Hooks stay hidden until clicked, then load on click & preserve form state across tabs
    assert page.locator("#simpleAngleSuggestions").count() == 0
    page.fill("#simpleTopicInput", "Consistent Hashing")
    page.click("#btnSuggestSimpleAngles")
    page.wait_for_selector("#simpleAngleSuggestions button", timeout=30000)
    assert page.locator("#simpleAngleSuggestions button").count() >= 3
    page.click("#simpleAngleSuggestions button >> nth=0")
    assert len(page.input_value("#simpleAngleInput").strip()) > 5

    page.click('#createHubSubNav button:has-text("Pro Editor")')
    assert page.locator("#scriptHookSuggestionsList").count() == 0
    page.wait_for_selector("#topicInput", timeout=5000)
    page.click("#scriptSuggestHooksBtn")
    page.wait_for_selector("#scriptHookSuggestionsList button", timeout=30000)
    assert page.locator("#scriptHookSuggestionsList button").count() >= 3

    page.click('#createHubSubNav button:has-text("Quick Video")')
    page.wait_for_selector("#simpleTopicInput", timeout=5000)
    page.fill("#simpleTopicInput", "Problem of State of Hormones")
    page.fill("#simpleAngleInput", "Maritime strait chokepoint & LNG escalation")
    page.fill("#simpleContentInput", "20% of global LNG transits narrow strait chokepoints.")
    page.click('#view-simple [data-testid="smartAdvisorBtn"]')
    page.wait_for_selector('#view-simple [data-testid="smartAdvisorResults"]', timeout=8000)
    advisor_txt = page.inner_text('#view-simple [data-testid="smartAdvisorResults"]')
    assert "Paper-Drawn Ink Sketch" in advisor_txt

    page.click('#createHubSubNav button:has-text("Pro Editor")')
    page.wait_for_selector("#topicInput", timeout=5000)
    assert page.input_value("#topicInput") == "Problem of State of Hormones"
    assert page.input_value("#angleInput") == "Maritime strait chokepoint & LNG escalation"

    # Verify Visual Engine & Clips (view=6) uses white/light cards in Light Mode, not old black widgets
    page.goto(f"{page._craft_base_url}/?view=6", wait_until="networkidle")
    page.wait_for_selector("#view-6", timeout=5000)
    v6_bg = page.evaluate("() => getComputedStyle(document.querySelector('#view-6')).backgroundColor")
    assert v6_bg == "rgb(255, 255, 255)", f"Expected white Visual Engine card in light mode, got {v6_bg}"

    # Verify pasting URL in Dashboard Video Analyzer carries URL into Analyzer page and starts analysis
    page.goto(f"{page._craft_base_url}/?view=dashboard", wait_until="networkidle")
    page.wait_for_selector("#bentoAnalyzerUrl", timeout=5000)
    test_yt_url = "https://www.youtube.com/watch?v=KVOhC9KbOFg"
    page.fill("#bentoAnalyzerUrl", test_yt_url)
    page.click("#btnBentoAnalyze")
    page.wait_for_selector("#analyzerUrlInput", timeout=5000)
    assert page.input_value("#analyzerUrlInput") == test_yt_url
    page.evaluate("() => { if (document.querySelector('#analyzerCancelBtn')) document.querySelector('#analyzerCancelBtn').click(); }")

    assert page._craft_errors == []
    assert page._craft_failed_requests == []


@pytest.mark.e2e
def test_research_trends_videos_and_gaps_actions(browser_page):
    """Verify Trending Topics Use icon button, Trending Videos target=_blank link + Analyze This, and 6+ Missing Content gaps."""
    import json

    page = browser_page
    sample_yt = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    page.route(
        "**/api/module1/trends",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "context": "Redis",
                "trends": [{"topic": "Redis Valkey Fork Benchmarks", "source": "Google News RSS", "url": ""}],
                "videos": [{"title": "Redis Internals Deep Dive", "channel": "ByteByteGo", "url": sample_yt}],
            }),
        ),
    )
    page.route(
        "**/api/module2/gaps",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "gaps": [
                    {"title": f"Redis Gap {i}", "demand_score": 90 - i, "angle": "Real failure mode", "recommended_length": "90s"}
                    for i in range(1, 7)
                ]
            }),
        ),
    )
    page.route(
        "**/api/analyzer/url",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"slug": "redis_test", "meta": {"title": "Redis Internals Deep Dive"}, "telemetry": {}, "analysis": {}}),
        ),
    )

    page.goto(f"{page._craft_base_url}/?view=1", wait_until="networkidle")
    page.wait_for_selector("#btnScanAll")
    page.fill("#ctxInput", "Redis")
    page.click("#btnScanAll")

    page.wait_for_selector('#trendsList [data-testid="btnUseTrendingTopic"]', timeout=5000)
    assert page.locator("#gapsList > div").count() == 6

    vid_link = page.locator("#videosList a").first
    assert vid_link.get_attribute("href") == sample_yt
    assert vid_link.get_attribute("target") == "_blank"
    assert page.locator('#videosList [data-testid="btnAnalyzeTrendingVideo"]').count() == 1

    # Clicking "Use" on a Trending Topic loads it into Pro Editor Script step
    page.click('#trendsList [data-testid="btnUseTrendingTopic"]')
    page.wait_for_selector("#topicInput", timeout=5000)
    assert page.input_value("#topicInput") == "Redis Valkey Fork Benchmarks"

    # Returning to Research & Gaps preserves scanned items and "Analyze This" hands off URL to Video Analyzer
    page.goto(f"{page._craft_base_url}/?view=1", wait_until="networkidle")
    page.wait_for_selector("#ctxInput")
    page.fill("#ctxInput", "Redis")
    page.click("#btnScanAll")
    page.wait_for_selector('#videosList [data-testid="btnAnalyzeTrendingVideo"]', timeout=5000)
    page.click('#videosList [data-testid="btnAnalyzeTrendingVideo"]')
    page.wait_for_selector("#analyzerUrlInput", timeout=5000)
    assert page.input_value("#analyzerUrlInput") == sample_yt

    assert page._craft_errors == []
    assert page._craft_failed_requests == []


@pytest.mark.e2e
def test_fixer_agent_shows_top_global_progress_bar(browser_page):
    """Verify running Fixer Agent surfaces progress in the top #globalTaskBanner as well as #fixerExecutionBox."""
    import json
    import time

    page = browser_page
    page.route(
        "**/api/module7/history",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "items": [{
                    "slug": "fixer_prog_demo",
                    "topic": "Fixer Progress Demo",
                    "issues": [{"type": "content", "severity": "medium", "detail": "Sample QA issue"}],
                    "planned_fixes": ["Normalize audio loudness", "Bridge blank transition gaps"],
                }]
            }),
        ),
    )

    def delayed_fixer_step(route):
        time.sleep(0.35)
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"ok": True, "video_url": "/projects/fixer_prog_demo/fixed.mp4"}),
        )

    page.route("**/api/module7/fixer_step", delayed_fixer_step)

    page.goto(f"{page._craft_base_url}/?view=7", wait_until="networkidle")
    page.wait_for_selector("#qaRecentHistoryCard", timeout=5000)
    page.click("#qaRecentHistoryCard button")
    page.click("#btnRunFixer")
    page.wait_for_selector("#appModal", timeout=3000)
    page.click('#appModal button:has-text("Apply Fixes")')

    page.wait_for_selector("#globalTaskBanner", timeout=4000)
    banner_msg = page.inner_text("#globalTaskMsg")
    assert "Step" in banner_msg or "Fixer" in banner_msg, banner_msg
    assert page.locator("#globalTaskProgressBar").is_visible()
    page.wait_for_selector("#fixerExecutionBox", timeout=5000)
    page.wait_for_selector("#globalTaskBanner", state="detached", timeout=10000)

    assert page._craft_errors == []
    assert page._craft_failed_requests == []


