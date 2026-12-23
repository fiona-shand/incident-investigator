"""A scripted stand-in for the Claude API.

It checks the wiring (SDK, MCP server, report, citations, limits) for free.
It does not reason, so passing says nothing about how good the agent is. Evals measure that.
"""

import json
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPORT_TOOL = "StructuredOutput"


class FakeClaude:
    def __init__(self, invented_ref: str | None = None, input_tokens: int = 100, no_credit: bool = False):
        self.no_credit = no_credit
        self.input_tokens = input_tokens
        self.invented_ref = invented_ref
        self.offered_tools: set[str] = set()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_HEAD(self):
                self.send_response(200)
                self.end_headers()

            def do_GET(self):
                self.reply_json({"data": []})

            def reply_json(self, body, status=200):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
                if not self.path.startswith("/v1/messages"):
                    return self.reply_json({})
                if "count_tokens" in self.path:
                    return self.reply_json({"input_tokens": 100})
                if fake.no_credit:
                    return self.reply_json({"type": "error", "error": {
                        "type": "invalid_request_error",
                        "message": "Your credit balance is too low to access the Anthropic API."}}, status=400)
                blocks = fake.next_blocks(body)
                if not body.get("stream"):
                    return self.reply_json(fake.message(body, blocks))
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for event in fake.events(body, blocks):
                    self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()

    def next_blocks(self, body: dict) -> list[dict]:
        tools = {tool["name"] for tool in body.get("tools", [])}
        self.offered_tools |= tools
        if REPORT_TOOL not in tools:
            return [{"type": "text", "text": "ok"}]
        turn = sum(message["role"] == "assistant" for message in body["messages"])
        if not any(name.startswith("mcp__evidence__") for name in tools):
            turn += 2  # the baseline has no tools, so it goes straight to the report

        def use(name, number, **arguments):
            return {"type": "tool_use", "id": f"toolu_{turn}_{number}", "name": name, "input": arguments}

        if turn == 0:
            return [use("mcp__evidence__list_alerts", 1), use("mcp__evidence__list_deploys", 2)]
        if turn == 1:
            return [use("mcp__evidence__search_logs", 1, service="payments", level="warning", limit=3)]
        if turn == 2:
            log_ref = re.search(r"log:\w+:\d+|deploy:1", json.dumps(body["messages"]))[0]
            return [use(REPORT_TOOL, 1, status="cause_found", category="bad_deploy", service="payments",
                        cause="Scripted test answer.", confidence="high", ruled_out=[], next_step="None.",
                        evidence=[{"ref": "deploy:1", "shows": "a deploy"},
                                  {"ref": self.invented_ref or log_ref, "shows": "a rejected charge"}])]
        return [{"type": "text", "text": "Done."}]

    def message(self, body, blocks):
        used_tool = any(block["type"] == "tool_use" for block in blocks)
        return {"id": f"msg_{uuid.uuid4().hex}", "type": "message", "role": "assistant", "model": body["model"],
                "content": blocks, "stop_reason": "tool_use" if used_tool else "end_turn",
                "stop_sequence": None, "usage": {"input_tokens": self.input_tokens, "output_tokens": 10}}

    def events(self, body, blocks):
        message = self.message(body, blocks)
        yield {"type": "message_start", "message": {**message, "content": [], "stop_reason": None}}
        for index, block in enumerate(blocks):
            if block["type"] == "tool_use":
                empty, delta = {**block, "input": {}}, {"type": "input_json_delta",
                                                        "partial_json": json.dumps(block["input"])}
            else:
                empty, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": block["text"]}
            yield {"type": "content_block_start", "index": index, "content_block": empty}
            yield {"type": "content_block_delta", "index": index, "delta": delta}
            yield {"type": "content_block_stop", "index": index}
        yield {"type": "message_delta", "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None},
               "usage": {"output_tokens": 10}}
        yield {"type": "message_stop"}
