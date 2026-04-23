import os
from pathlib import Path

from playwright.sync_api import sync_playwright


DEFAULT_OUTPUT = Path(__file__).resolve().parent / ".auth" / "storage-state.json"


def _env(name, default=None):
    value = os.environ.get(name, default)
    if isinstance(value, str):
        value = value.strip()
    return value


def main():
    output_path = Path(_env("VEO_STORAGE_STATE_OUTPUT", str(DEFAULT_OUTPUT))).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    email = _env("VEO_EMAIL")
    password = _env("VEO_PASSWORD")
    login_url = _env("VEO_LOGIN_URL", "https://www.veo.com/en-us")
    library_url = _env("VEO_LIBRARY_URL", "https://app.veo.co/library")
    headless = _env("VEO_HEADLESS", "false").lower() == "true"

    print(f"Opening Chromium for Veo login. Storage state will be saved to: {output_path}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless)
        context = browser.new_context()
        page = context.new_page()

        try:
            page.goto(login_url, wait_until="domcontentloaded")

            if email and password:
                try:
                    page.get_by_role("button", name="Login").first.click(timeout=5000)
                except Exception:
                    pass

                try:
                    page.get_by_label("Email").first.fill(email, timeout=5000)
                    page.get_by_label("Password").first.fill(password, timeout=5000)
                    page.get_by_role("button", name="Log in").first.click(timeout=5000)
                except Exception:
                    print("Automatic field fill did not complete. Finish login manually in the browser window.")
            else:
                print("No VEO_EMAIL/VEO_PASSWORD provided. Finish login manually in the browser window.")

            print("After Veo finishes logging you in and the library is visible, press Enter here to save the session.")
            input()

            page.goto(library_url, wait_until="networkidle")
            context.storage_state(path=str(output_path))
            print(f"Saved storage state to {output_path}")
            print("Set VEO_STORAGE_STATE_PATH to this file before using Import from Veo.")
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
