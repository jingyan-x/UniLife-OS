"""Browser acceptance for Stage 1. Start scripts/dev.sh before running."""
import argparse
import os

from playwright.sync_api import expect, sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", help="Installed browser channel, e.g. msedge")
    args = parser.parse_args()
    origin = "http://127.0.0.1:5173"
    port = os.environ.get("UNILIFE_PORT", "8000")
    api = os.environ.get("VITE_API_BASE_URL") or os.environ.get("VITE_API_ORIGIN") or f"http://127.0.0.1:{port}"
    health = api.rstrip("/") + "/api/health"
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=args.channel)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if "CORS policy" in msg.text else None)
        page.goto(origin)
        status = page.get_by_role("status")
        expect(status).to_contain_text("后端已连接")

        page.route(health, lambda route: route.abort("connectionrefused"))
        page.get_by_role("button", name="重新检测").click()
        expect(status).to_contain_text("连接失败")
        page.unroute(health)
        with page.expect_response(lambda response: response.url == health and response.status == 200) as pending:
            page.get_by_role("button", name="重新检测").click()
        expect(status).to_contain_text("后端已连接")
        assert pending.value.json() == {"status": "ok", "service": "unilife", "api_version": "1"}
        assert pending.value.header_value("access-control-allow-origin") == origin
        assert not errors, errors
        browser.close()
    print("Cross-origin browser health check and retry passed.")


if __name__ == "__main__":
    main()
