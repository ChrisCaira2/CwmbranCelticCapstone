import os
import re
import shutil
import time
from pathlib import Path
from tempfile import mkdtemp

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


class VeoImportError(Exception):
    pass


def _log(message):
    print(f"[veo-import] {message}", flush=True)


def _env(name, default=None):
    value = os.environ.get(name, default)
    if isinstance(value, str):
        value = value.strip()
    return value


def _require_config():
    storage_state_path = _env("VEO_STORAGE_STATE_PATH")
    email = _env("VEO_EMAIL")
    password = _env("VEO_PASSWORD")

    if storage_state_path:
        _log(f"Using storage state from {storage_state_path}")
        return {
            "storage_state_path": storage_state_path,
            "email": email,
            "password": password,
        }

    if email and password:
        _log("Using Veo email/password environment variables")
        return {
            "storage_state_path": None,
            "email": email,
            "password": password,
        }

    raise VeoImportError(
        "Veo importer is not configured. Set VEO_STORAGE_STATE_PATH for a saved session "
        "or provide VEO_EMAIL and VEO_PASSWORD as environment variables."
    )


def _login_if_needed(page, email, password):
    if "login" not in page.url.lower():
        _log(f"Login not required; current page is {page.url}")
        return

    _log(f"Login required at {page.url}")

    if not email or not password:
        raise VeoImportError(
            "Veo redirected to login, but no VEO_EMAIL/VEO_PASSWORD values were configured."
        )

    email_input = page.get_by_label("Email").or_(page.get_by_placeholder("Email"))
    password_input = page.get_by_label("Password").or_(page.get_by_placeholder("Password"))

    email_input.first.fill(email)
    password_input.first.fill(password)

    submit = (
        page.get_by_role("button", name="Log in")
        .or_(page.get_by_role("button", name="Login"))
        .or_(page.get_by_role("button", name="Sign in"))
    )
    submit.first.click()
    page.wait_for_load_state("networkidle")
    _log(f"Login flow completed; current page is {page.url}")


def _open_recordings(page):
    recordings_url = _env("VEO_RECORDINGS_URL") or _env("VEO_LIBRARY_URL")
    app_home_url = _env("VEO_APP_URL", "https://app.veo.co/")

    if recordings_url:
        _log(f"Opening Veo recordings at {recordings_url}")
        page.goto(recordings_url, wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle")
        _log(f"Recordings load complete; current page is {page.url}")
        return

    _log(f"Opening Veo app home at {app_home_url}")
    page.goto(app_home_url, wait_until="domcontentloaded")
    page.wait_for_load_state("networkidle")
    _log(f"App home load complete; current page is {page.url}")

    nav_candidates = [
        page.get_by_role("link", name=re.compile("recordings", re.IGNORECASE)),
        page.get_by_role("link", name=re.compile("library", re.IGNORECASE)),
        page.get_by_role("button", name=re.compile("recordings", re.IGNORECASE)),
        page.get_by_role("button", name=re.compile("library", re.IGNORECASE)),
        page.locator('a[href*="/recordings"]'),
        page.locator('a[href*="/library"]'),
    ]

    for locator in nav_candidates:
        candidate = _first_visible(locator)
        if candidate is None:
            continue
        _log("Navigating to Veo recordings from app navigation")
        candidate.click()
        page.wait_for_load_state("networkidle")
        _log(f"Navigation complete; current page is {page.url}")
        return

    raise VeoImportError(
        "Could not navigate to Veo recordings. Set VEO_RECORDINGS_URL to your club recordings page."
    )


def _collect_visible_menu_text(page):
    selectors = [
        '[role="menu"] [role="menuitem"]',
        '[role="menu"] button',
        '[role="dialog"] button',
        '[data-radix-popper-content-wrapper] button',
    ]

    texts = []
    for selector in selectors:
        try:
            values = page.locator(selector).all_inner_texts()
        except Exception:
            continue

        for value in values:
            cleaned = " ".join(value.split())
            if cleaned and cleaned not in texts:
                texts.append(cleaned)

    return texts


def _menu_has_pattern(texts, pattern):
    for text in texts:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def _is_account_menu_text(texts):
    return _menu_has_pattern(texts, r"account settings|log out|privacy policy")


def _is_row_action_menu_text(texts):
    return _menu_has_pattern(texts, r"\bdownload\b|\bshare\b")


def _collect_visible_dialog_text(page):
    selectors = [
        '[role="dialog"]',
        '[aria-modal="true"]',
        '[data-radix-popper-content-wrapper]',
    ]

    texts = []
    for selector in selectors:
        try:
            count = page.locator(selector).count()
        except Exception:
            continue

        for index in range(count):
            candidate = page.locator(selector).nth(index)
            try:
                if not candidate.is_visible():
                    continue
                text = " ".join((candidate.inner_text() or "").split())
                if text and text not in texts:
                    texts.append(text[:500])
            except Exception:
                continue

    return texts


def _dialog_has_download_choices(texts):
    return _menu_has_pattern(texts, r"download all saved clips|download full game")


def _wait_for_download_modal(page, timeout_ms=5000):
    deadline = time.time() + (timeout_ms / 1000)
    last_texts = []

    while time.time() < deadline:
        texts = _collect_visible_dialog_text(page)
        if texts:
            last_texts = texts
        if _dialog_has_download_choices(texts):
            return texts
        page.wait_for_timeout(200)

    return last_texts


def _find_dialog_action_by_text(page, pattern):
    selectors = [
        '[role="dialog"] button',
        '[role="dialog"] a',
        '[role="dialog"] div',
        '[aria-modal="true"] button',
        '[aria-modal="true"] a',
        '[aria-modal="true"] div',
    ]

    matches = []
    for selector in selectors:
        locator = page.locator(selector).filter(has_text=pattern)
        count = locator.count()
        for index in range(count):
            candidate = locator.nth(index)
            try:
                if not candidate.is_visible():
                    continue
                text = " ".join((candidate.inner_text() or "").split())
                if not text:
                    continue
                matches.append((len(text), candidate, text))
            except Exception:
                continue

    if not matches:
        return None

    matches.sort(key=lambda item: item[0])
    return matches[0][1]


def _menu_candidate_summaries(locator):
    script = """
    nodes => nodes.map((node, index) => {
      const text = (node.closest('article, li, [role="listitem"], [data-testid], section, div')?.innerText || node.innerText || '')
        .replace(/\\s+/g, ' ')
        .trim()
        .slice(0, 180);
      return {
        index,
        ariaLabel: node.getAttribute('aria-label') || '',
        title: node.getAttribute('title') || '',
        text
      };
    })
    """
    try:
        return locator.evaluate_all(script)
    except Exception:
        return []


def _row_summaries(locator):
    script = """
    nodes => nodes.map((node, index) => {
      const text = (node.innerText || '')
        .replace(/\\s+/g, ' ')
        .trim()
        .slice(0, 240);
      return { index, text };
    })
    """
    try:
        return locator.evaluate_all(script)
    except Exception:
        return []


def _is_likely_match_row(summary_text):
    normalized = summary_text.lower()
    if not normalized:
        return False

    blocked_terms = [
        "account settings",
        "language",
        "log out",
        "help center",
        "status page",
        "privacy policy",
        "terms and conditions",
        "academy on youtube",
        "product updates",
        "book a support call",
        "book a call to share feedback",
        "book an onboarding call",
        "suggest ideas",
        "batch actions",
        "showing ",
        "active (",
        "expiring soon",
        "expired (",
    ]
    if any(term in normalized for term in blocked_terms):
        return False

    signals = 0
    if re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\b", normalized):
        signals += 1
    if re.search(r"\b20\d{2}\b", normalized):
        signals += 1
    if re.search(r"\b\d{1,2}:\d{2}:\d{2}\b", normalized):
        signals += 1
    if "vs." in normalized or " v " in normalized or " v." in normalized:
        signals += 1
    if "seen by" in normalized:
        signals += 1
    if re.search(r"\bvc\d", normalized):
        signals += 1
    if "highlights" in normalized:
        signals += 1

    return signals >= 2


def _is_primary_match_row(summary_text):
    normalized = summary_text.lower()
    if not _is_likely_match_row(summary_text):
        return False

    has_duration = bool(re.search(r"\b\d{1,2}:\d{2}:\d{2}\b", normalized))
    has_year = bool(re.search(r"\b20\d{2}\b", normalized))

    # Prefer the full, top-level recording rows rather than nested child divs.
    return has_duration and has_year


def _unique_preserve_order(items):
    seen = set()
    result = []
    for item in items:
        key = " ".join(item.split())
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _find_action_by_text(page, pattern):
    selectors = [
        '[role="menu"] [role="menuitem"]',
        '[role="menu"] button',
        '[role="menu"] a',
        '[role="menu"] div',
        '[role="dialog"] button',
        '[role="dialog"] a',
        '[role="dialog"] div',
        '[data-radix-popper-content-wrapper] button',
        '[data-radix-popper-content-wrapper] a',
        '[data-radix-popper-content-wrapper] div',
        'button',
        'a',
        'div',
        'span',
        '[role="menuitem"]',
    ]

    matches = []
    for selector in selectors:
        locator = page.locator(selector).filter(has_text=pattern)
        count = locator.count()
        for index in range(count):
            candidate = locator.nth(index)
            try:
                if not candidate.is_visible():
                    continue
                text = " ".join((candidate.inner_text() or "").split())
                if not text:
                    continue
                matches.append((len(text), candidate, text))
            except Exception:
                continue

    if not matches:
        return None

    # Prefer the most specific visible element, not a large wrapper container.
    matches.sort(key=lambda item: item[0])
    return matches[0][1]


def _first_visible(locator):
    count = locator.count()
    for index in range(count):
        candidate = locator.nth(index)
        try:
            if candidate.is_visible():
                return candidate
        except Exception:
            continue
    return None


def _rightmost_visible_button(locator):
    count = locator.count()
    visible = []

    for index in range(count):
        candidate = locator.nth(index)
        try:
            if not candidate.is_visible():
                continue
            box = candidate.bounding_box()
            if box is None:
                continue
            visible.append((box["x"], candidate))
        except Exception:
            continue

    if not visible:
        return None

    visible.sort(key=lambda item: item[0])
    return visible[-1][1]


def _get_match_rows(page):
    selectors = [
        "main .recording-item",
        "main .recording-item-container",
        "main .recording-item-content",
        "main [class*='recording-item']",
        "main > div div",
    ]

    for selector in selectors:
        rows = page.locator(selector)
        count = rows.count()
        _log(f"Scanning row selector '{selector}' found {count} candidate row(s)")
        if count == 0:
            continue

        row_summaries = _row_summaries(rows)
        matched = []
        seen = set()

        for index in range(count):
            summary = row_summaries[index] if index < len(row_summaries) else {}
            summary_text = (summary or {}).get("text", "")
            if summary_text:
                _log(f"Row candidate {index + 1} summary: {summary_text[:160]}")

            if not _is_primary_match_row(summary_text):
                continue

            normalized = " ".join(summary_text.split())
            if normalized in seen:
                continue
            seen.add(normalized)
            matched.append((rows.nth(index), normalized))

        if matched:
            return matched

    return []


def _get_row_menu_button(row):
    action_areas = [
        row.locator(".recording-item-extras-container"),
        row.locator("[class*='recording-item-extras']"),
        row,
    ]

    for area in action_areas:
        try:
            if area.count() == 0:
                continue
            area = area.first
        except Exception:
            continue

        controls = area.locator("button, [role='button']")
        count = controls.count()
        visible = []

        for index in range(count):
            candidate = controls.nth(index)
            try:
                if not candidate.is_visible():
                    continue
                text = " ".join((candidate.inner_text() or "").split()).lower()
                aria_label = (candidate.get_attribute("aria-label") or "").strip().lower()
                title = (candidate.get_attribute("title") or "").strip().lower()
                combined = " ".join(part for part in [text, aria_label, title] if part)

                # Skip the Highlights pill/button; we want the far-right kebab/menu control.
                if "highlight" in combined:
                    continue

                box = candidate.bounding_box()
                if box is None:
                    continue

                visible.append((box["x"], candidate, combined))
            except Exception:
                continue

        if visible:
            visible.sort(key=lambda item: item[0])
            return visible[-1][1]

    return None


def _click_row_kebab_by_position(page, row):
    target_areas = [
        row.locator(".recording-item-extras-container"),
        row.locator("[class*='recording-item-extras']"),
        row,
    ]

    for area in target_areas:
        try:
            if area.count() == 0:
                continue
            area = area.first
            box = area.bounding_box()
            if box is None:
                continue

            # Aim near the far-right edge where the kebab icon sits.
            x = box["x"] + box["width"] - 18
            y = box["y"] + min(max(box["height"] * 0.5, 18), box["height"] - 18)
            page.mouse.click(x, y)
            page.wait_for_timeout(300)
            return True
        except Exception:
            continue

    return False


def _open_row_action_menu(page, row, summary_text, index):
    try:
        row.scroll_into_view_if_needed(timeout=2000)
    except Exception:
        pass

    button = _get_row_menu_button(row)
    if button is not None:
        try:
            button.click(timeout=5000, force=True)
            page.wait_for_timeout(250)
            visible_text = _collect_visible_menu_text(page)
            if _is_row_action_menu_text(visible_text):
                return True

            # Some Veo row popups are plain divs without menu roles; detect exact popup actions directly.
            direct_download = _find_action_by_text(page, re.compile(r"^\s*download\s*$", re.IGNORECASE))
            direct_share = _find_action_by_text(page, re.compile(r"^\s*share\s*$", re.IGNORECASE))
            if direct_download is not None or direct_share is not None:
                _log(f"Row {index} opened plain popup actions after button click")
                return True

            if _is_account_menu_text(visible_text):
                _log(f"Row {index} opened account menu after button click; retrying by position")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass
        except Exception as exc:
            _log(f"Row {index} button click did not open row menu cleanly: {exc}")

    clicked = _click_row_kebab_by_position(page, row)
    if not clicked:
        return False

    visible_text = _collect_visible_menu_text(page)
    if _is_row_action_menu_text(visible_text):
        return True

    direct_download = _find_action_by_text(page, re.compile(r"^\s*download\s*$", re.IGNORECASE))
    direct_share = _find_action_by_text(page, re.compile(r"^\s*share\s*$", re.IGNORECASE))
    if direct_download is not None or direct_share is not None:
        _log(f"Row {index} opened plain popup actions after position click")
        return True

    if visible_text:
        _log(f"Visible menu text for match menu {index}: {visible_text}")
    return False


def _fallback_match_menu_rows(page):
    rows = page.locator("main *").filter(
        has_text=re.compile(r"(?:vs\.| v |seen by|\d{1,2}:\d{2}:\d{2}|vc\d)", re.IGNORECASE)
    )
    row_count = rows.count()
    _log(f"Fallback scan found {row_count} broad row candidate(s)")

    matched_rows = []
    seen = set()
    for index in range(row_count):
        row = rows.nth(index)
        try:
            if not row.is_visible():
                continue
        except Exception:
            continue

        try:
            row.scroll_into_view_if_needed(timeout=2000)
        except Exception:
            pass

        summary = _row_summaries(row).pop() if row_count == 1 else _row_summaries(rows.nth(index))
        summary_text = (summary or {}).get("text", "")
        if not _is_primary_match_row(summary_text):
            continue

        normalized = " ".join(summary_text.split())
        if normalized in seen:
            continue
        seen.add(normalized)
        _log(f"Fallback matched row {index + 1}: {summary_text[:160]}")
        matched_rows.append((row, {"text": summary_text}))

    return matched_rows


def _get_match_menu_rows(page):
    rows = _get_match_rows(page)
    matched_rows = []

    for index, (row, summary_text) in enumerate(rows, start=1):
        _log(f"Matched row {index} with summary '{summary_text[:140]}'")
        matched_rows.append((row, {"text": summary_text}))

    if len(matched_rows) <= 1:
        _log("Primary row scan found too few match buttons; trying fallback scan")
        fallback_rows = _fallback_match_menu_rows(page)
        if len(fallback_rows) > len(matched_rows):
            matched_rows = fallback_rows

    return matched_rows


def _download_match_archives(page, downloads_dir):
    downloaded_archives = []

    menu_rows = _get_match_menu_rows(page)
    _log(f"Found {len(menu_rows)} match menu row(s)")
    if not menu_rows:
        generic_buttons = page.locator('button[aria-haspopup="menu"]')
        generic_summaries = _menu_candidate_summaries(generic_buttons)
        if generic_summaries:
            _log(f"Generic menu candidates seen on page: {generic_summaries}")
        raise VeoImportError(
            "No Veo match action menus were found in the library. The selectors may need adjusting."
        )

    for index, (row, summary) in enumerate(menu_rows, start=1):
        try:
            if summary:
                _log(f"Opening match menu {index} with context: {summary}")
            else:
                _log(f"Opening match menu {index}")

            if not _open_row_action_menu(page, row, summary.get("text", ""), index):
                _log(f"No download action found for match menu {index}")
                continue

            download_action = _find_action_by_text(page, re.compile(r"^\s*download\s*$", re.IGNORECASE))

            if download_action is None:
                visible_text = _collect_visible_menu_text(page)
                if visible_text:
                    _log(f"Visible menu text for match menu {index}: {visible_text}")
                _log(f"No download action found for match menu {index}")
                continue

            download_action.wait_for(timeout=4000)
            download_action.click(timeout=5000, force=True)
            _log(f"Clicked download action for match menu {index}")

            dialog_texts = _wait_for_download_modal(page, timeout_ms=6000)
            if dialog_texts:
                _log(f"Visible follow-up text for match menu {index}: {dialog_texts}")

            download_all_saved = _find_dialog_action_by_text(
                page, re.compile(r"^download all saved clips", re.IGNORECASE)
            ) or _find_action_by_text(
                page, re.compile(r"^download all saved clips", re.IGNORECASE)
            )

            if download_all_saved is None:
                _log(f"'Download all saved clips' not available for match menu {index}")
                continue

            download_all_saved.wait_for(timeout=5000)
            with page.expect_download(timeout=30000) as download_info:
                download_all_saved.click(timeout=5000, force=True)

            download = download_info.value
            suggested = download.suggested_filename
            if not suggested.lower().endswith(".zip"):
                _log(f"Skipped non-zip download for match menu {index}: {suggested}")
                continue

            target = Path(downloads_dir, suggested)
            if target.exists():
                stem = target.stem
                suffix = target.suffix
                target = Path(downloads_dir, f"{stem}-{index}{suffix}")
            download.save_as(target)
            _log(f"Saved zip for match menu {index} to {target}")
            downloaded_archives.append({
                "filename": target.name,
                "path": str(target),
                "matchIndex": index,
            })
        except PlaywrightTimeoutError as exc:
            _log(f"Timed out on match menu {index}: {exc}")
            continue
        except Exception as exc:
            _log(f"Skipping match menu {index} after unexpected error: {exc}")
            continue
        finally:
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass

    return downloaded_archives


def import_match_archives_from_veo():
    config = _require_config()
    headless = _env("VEO_HEADLESS", "true").lower() != "false"
    downloads_dir = mkdtemp(prefix="veo-import-")
    _log(f"Launching Chromium with headless={headless}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless)

        context_options = {
            "accept_downloads": True,
        }
        if config["storage_state_path"]:
            context_options["storage_state"] = config["storage_state_path"]

        context = browser.new_context(**context_options)
        page = context.new_page()

        try:
            _open_recordings(page)
            _login_if_needed(page, config["email"], config["password"])
            _open_recordings(page)

            archives = _download_match_archives(page, downloads_dir)
            if not archives:
                raise VeoImportError(
                    "No downloadable Veo clip archives were found for the current account."
                )

            _log(f"Collected {len(archives)} archive(s)")
            return {
                "downloads_dir": downloads_dir,
                "archives": archives,
            }
        except PlaywrightTimeoutError as exc:
            shutil.rmtree(downloads_dir, ignore_errors=True)
            raise VeoImportError(
                "Timed out while talking to Veo. The login flow or library page may require updated selectors."
            ) from exc
        except Exception:
            _log("Importer failed with an unexpected exception")
            shutil.rmtree(downloads_dir, ignore_errors=True)
            raise
        finally:
            _log("Closing Playwright browser")
            context.close()
            browser.close()
