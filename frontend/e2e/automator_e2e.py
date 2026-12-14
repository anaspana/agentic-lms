"""Browser test of the automator, end to end.

Needs the backend and the front running on fresh demo data:
    cd backend && python -m app.seed && uvicorn app.main:app      (terminal 1)
    cd frontend && npm run dev                                     (terminal 2)
and Playwright once:
    pip install playwright && playwright install chromium
Then:
    python frontend/e2e/automator_e2e.py

Ana enrolls, then lets the automator do each recommended step: first on the exact page,
then by finding the object on a list page from its description. It cancels one action that
changes data and confirms the others. At the end every automated action must be in the
event log as done by the agent.
"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:5173"


def automate(page, confirm=True):
    page.wait_for_selector(".rec[data-intent]")
    intent = page.get_attribute(".rec", "data-intent")
    page.click("text=Uradi umesto mene")
    page.wait_for_selector(".auto-panel .ok, .auto-panel .error, .auto-confirm", timeout=20000)
    if page.query_selector(".auto-confirm"):
        page.click("text=Potvrdi" if confirm else "text=Otkaži")
        page.wait_for_selector(".auto-panel .ok, .auto-panel .error")
    result = page.inner_text(".auto-panel .ok, .auto-panel .error")
    assert page.query_selector(".auto-panel .error") is None, result
    page.click(".auto-panel >> text=Zatvori")
    print(f"  {intent}: {result}")
    return intent


def event_log(page):
    # read through the browser, which is already logged in, instead of a separate HTTP client
    return page.evaluate("""async () => {
        const token = localStorage.getItem('lms.token')
        const res = await fetch('/api/events', { headers: { Authorization: `Bearer ${token}` } })
        return res.json()
    }""")


def main():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(BASE)
        page.click("text=Prijavi se")
        page.wait_for_selector("text=Zdravo")
        page.goto(f"{BASE}/courses/1")
        page.wait_for_selector("form[data-form=enroll_course], ul.cards")
        if page.query_selector("form[data-form=enroll_course]") is None:
            raise SystemExit("Ana je već upisana, baza nije sveža. Zaustavi backend, u folderu backend "
                             "pokreni python -m app.seed, pa ponovo uvicorn app.main:app i ovaj test.")
        page.click("text=Upiši se")
        page.wait_for_selector("text=Obaveštenja")

        print("exact page:")
        page.select_option(".rec select", "exact")
        assert automate(page) == "read_announcement"
        with page.expect_download() as download:
            assert automate(page) == "download_material"
        print(f"  downloaded {download.value.suggested_filename}")

        print("found by description on the list page:")
        page.select_option(".rec select", "describe")
        for _ in range(2):
            with page.expect_download():
                assert automate(page) == "download_material"
        assert automate(page, confirm=False) == "submit_assignment"  # cancelled, nothing sent
        assert automate(page) == "submit_assignment"
        assert automate(page) == "register_exam"
        log = [(e["activity"], e["actor"]) for e in event_log(page)]
        browser.close()

    assert log[0] == ("enroll_course", "user")
    assert all(actor == "agent" for _, actor in log[1:]), log
    assert [a for a, _ in log].count("submit_assignment") == 1  # the cancelled one left no trace
    assert not errors, errors
    print(f"event log: {len(log)} events, all automated ones by the agent")


if __name__ == "__main__":
    main()