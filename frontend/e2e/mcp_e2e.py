"""Browser test of an MCP client acting for a student, end to end.

Needs the backend and the front running on fresh demo data (see automator_e2e.py), and
Playwright. Run from the repository root:
    python frontend/e2e/mcp_e2e.py             # the automator goes straight to the form
    python frontend/e2e/mcp_e2e.py describe    # it finds the course by name on the course list

An MCP client (the server in backend/agent/mcp_server.py, logged in as Ana) proposes to enroll
her and then to open the welcome announcement. Opening an announcement only reads, so it would
run at once, but before enrollment it is refused with NOT_ENROLLED. Enrolling changes data, so it
waits in the app: Ana sees the proposal, lets the automator carry it out, confirms it, and the
event log shows the agent did it on her behalf.
"""
import json
import sys
import urllib.request
from pathlib import Path

import anyio
import httpx
from mcp.client.client import Client
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from agent.mcp_server import Lms, build_server  # noqa: E402

BACKEND, FRONT = "http://localhost:8000", "http://localhost:5173"
MODE = sys.argv[1] if len(sys.argv) > 1 else "exact"


def mcp_calls():
    http = httpx.Client(base_url=BACKEND, timeout=60)
    token = http.post("/api/login", json={"email": "ana@lms.test", "password": "test"}).json()["token"]
    server = build_server(Lms(http, token))
    out = {}

    async def run():
        async with Client(server) as client:
            out["tools"] = [t.name for t in (await client.list_tools()).tools]
            early = await client.call_tool("read_announcement", {"announcement_id": 1})
            out["early"] = json.loads(early.content[0].text)
            enroll = await client.call_tool("enroll_course", {
                "course_id": 1, "explanation": "Upiši se na kurs da bi videla materijale."})
            out["enroll"] = json.loads(enroll.content[0].text)

    anyio.run(run)
    return token, out


def main():
    token, out = mcp_calls()
    assert "enroll_course" in out["tools"] and "get_course_context" in out["tools"]
    assert out["early"] == {"detail": {"code": "NOT_ENROLLED"}}
    assert out["enroll"]["status"] == "pending"
    print("MCP: enrollment proposed, reading before enrollment refused")

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.add_init_script(f"localStorage.setItem('lms.automator.mode', '{MODE}')")
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(FRONT)
        page.click("text=Prijavi se")
        page.wait_for_selector(".proposals [data-pending]")
        assert "Upiši se na kurs" in page.inner_text(".proposals")
        page.click(".proposals >> text=Izvrši")
        page.wait_for_selector(".auto-confirm")
        page.click(".auto-panel >> text=Potvrdi")
        page.wait_for_selector(".auto-panel .ok")
        page.click(".auto-panel >> text=Zatvori")
        page.wait_for_selector(".proposals", state="detached")
        print(f"app: proposal carried out by the automator ({MODE}) and confirmed")
        browser.close()

    req = urllib.request.Request(f"{BACKEND}/api/events", headers={"Authorization": f"Bearer {token}"})
    log = [(e["activity"], e["actor"]) for e in json.load(urllib.request.urlopen(req))]
    assert log == [("enroll_course", "agent")], log
    assert not errors, errors
    print("event log: enrollment by the agent")


if __name__ == "__main__":
    main()
