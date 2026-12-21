"""MCP server: the LMS's forms as tools for any MCP client (Claude Desktop, an IDE, an agent).

    python -m agent.mcp_server            # over stdio, for an MCP client to start

It logs in as one user (LMS_EMAIL / LMS_PASSWORD, or LMS_TOKEN) against the running backend
(LMS_URL, default http://localhost:8000) and offers:

- one tool per form the user may use, built from the form's description (GET /api/forms):
  name, purpose and input schema come from the backend, so a new form is a new tool with no
  change here. Calling one goes through POST /api/agent/actions: a reading action runs at
  once as the agent; an action that changes data waits in the app until the user confirms it
  and watches the automator carry it out.
- read tools: the user's courses, the recommended next step, and what the knowledge graph says
  about the user in a course.

The server goes through the HTTP API like the front does, so every process rule applies.
"""
import json
import os

import anyio
import httpx
import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .llm import load_env

INSTRUCTIONS = (
    "Tools for a student's or teacher's account in the Agentic LMS. Start with get_recommendation "
    "or get_course_context to see where the user is. Actions that change data are not done at once: "
    "they wait for the user to confirm them in the app. Every result is JSON; errors carry a code."
)

EXPLANATION = {
    "type": "string",
    "description": "One sentence in Serbian telling the user why you propose this. Shown with the proposal.",
}

READ_TOOLS = [
    types.Tool(
        name="list_courses",
        description="All courses, with whether the user is enrolled.",
        input_schema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_recommendation",
        description="The most important next step across the user's courses, and one per course, "
                    "with the object it is about, the deadline and the page.",
        input_schema={"type": "object", "properties": {}},
    ),
    types.Tool(
        name="get_course_context",
        description="What the knowledge graph says about the user in a course: announcements with "
                    "their text, lessons and what they build on, assignments with deadlines and the "
                    "lessons they need, exams, and what the user has already done.",
        input_schema={"type": "object", "properties": {"course_id": {"type": "integer"}},
                      "required": ["course_id"]},
    ),
]


class Lms:
    """The backend's HTTP API, as the logged-in user."""

    def __init__(self, client: httpx.Client, token: str):
        self.client, self.headers = client, {"Authorization": f"Bearer {token}"}

    @classmethod
    def from_env(cls) -> "Lms":
        load_env()
        client = httpx.Client(base_url=os.environ.get("LMS_URL", "http://localhost:8000"), timeout=600)
        token = os.environ.get("LMS_TOKEN")
        if not token:
            r = client.post("/api/login", json={"email": os.environ["LMS_EMAIL"],
                                                "password": os.environ["LMS_PASSWORD"]})
            r.raise_for_status()
            token = r.json()["token"]
        return cls(client, token)

    def get(self, path: str):
        r = self.client.get(path, headers=self.headers)
        return r.status_code, r.json()

    def post(self, path: str, body: dict):
        r = self.client.post(path, json=body, headers=self.headers)
        return r.status_code, r.json()


def form_tool(form: dict) -> types.Tool:
    schema = json.loads(json.dumps(form["inputSchema"]))
    schema["properties"]["explanation"] = EXPLANATION
    if form["mutating"]:
        note = " Changes data: it is proposed to the user, who confirms it in the app."
    else:
        note = " Only reads: it runs at once on the user's behalf."
    return types.Tool(name=form["name"], title=form["title"], description=form["description"] + note,
                      input_schema=schema)


def build_server(lms: Lms) -> Server:
    def text(status: int, body) -> types.CallToolResult:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(body, ensure_ascii=False))],
            is_error=status >= 400,
        )

    async def list_tools(ctx, params) -> types.ListToolsResult:
        _, forms = lms.get("/api/forms")
        return types.ListToolsResult(tools=READ_TOOLS + [form_tool(f) for f in forms])

    async def call_tool(ctx, params) -> types.CallToolResult:
        name, args = params.name, dict(params.arguments or {})
        if name == "list_courses":
            return text(*lms.get("/api/courses"))
        if name == "get_recommendation":
            return text(*lms.get("/api/next"))
        if name == "get_course_context":
            return text(*lms.get(f"/api/courses/{args.get('course_id')}/context"))
        _, forms = lms.get("/api/forms")
        if name not in {f["name"] for f in forms}:
            return text(404, {"code": "UNKNOWN_TOOL"})
        explanation = args.pop("explanation", None)
        return text(*lms.post("/api/agent/actions", {"activity": name, "params": args,
                                                     "explanation": explanation, "source": "mcp"}))

    return Server("agentic-lms", version="1.0", instructions=INSTRUCTIONS,
                  on_list_tools=list_tools, on_call_tool=call_tool)


def main() -> None:
    server = build_server(Lms.from_env())

    async def run():
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    anyio.run(run)


if __name__ == "__main__":
    main()
