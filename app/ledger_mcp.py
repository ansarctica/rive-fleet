"""One private stdio MCP server per Ask Rive investigation.

Only the parent chooses the file. No report loader, operator state, URLs,
commands, paths or write operations are exposed through the tool.
"""

import json
import sys
from pathlib import Path

if __name__ == "__main__":
    # Started with -I -S. Only add this application directory for the query module.
    sys.path.append(str(Path(__file__).resolve().parent))
    import ledger_queries as queries
else:
    from . import ledger_queries as queries

NAME = "read_ledger"
TOOL = {
    "name": NAME,
    "description": queries.DESCRIPTION,
    "inputSchema": queries.SCHEMA,
    "annotations": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
}
SECTIONS = frozenset(
    queries.SCHEMA["properties"]["requests"]["items"]["properties"]["section"]["enum"]
)
MAX_LINE = 128 * 1024


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Access:
    """Only the server owns this scope and its counts across verification retries."""

    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.sums = {}
        self.metrics = {"batches": 0, "queries": 0, "sections": []}

    def collect(self, folder):
        # A retry must prove every sum again, using its own reader.
        self.sums = {}
        with (Path(folder) / "operands.jsonl").open(encoding="utf-8") as entries:
            for row in entries:
                key, fields = json.loads(row)
                self.sums[key] = "sum:" + ",".join(fields)
        stats = statistics(folder)
        for key in ("batches", "queries"):
            self.metrics[key] += stats[key]
        self.metrics["sections"] = sorted(
            set(self.metrics["sections"]).union(stats["sections"])
        )


def configure(folder, snapshot):
    """Private temporary directory, no data in process arguments or environment."""
    path = Path(folder) / "snapshot.json"
    path.write_bytes(snapshot)
    script = str(Path(__file__).resolve())
    args = ["-I", "-S", "-B", script, str(path)]
    return (
        "mcp_servers.rive={command="
        + encode(sys.executable)
        + ",args="
        + encode(args)
        + ",required=true}"
    )


def statistics(folder):
    # The MCP process records section names only. The model cannot supply telemetry.
    batches, count, sections = 0, 0, set()
    with (Path(folder) / "reads.jsonl").open(encoding="utf-8") as log:
        for line in log:
            names = json.loads(line)
            batches += 1
            count += len(names)
            sections.update(names)
    return {"batches": batches, "queries": count, "sections": sorted(sections)}


def _call(params, ledger, log):
    try:
        args = params.get("arguments")
        if not isinstance(args, dict) or set(args) != {"requests"}:
            raise ValueError
        requests = args["requests"]
        answer = ledger.query(requests)
        names = [
            req["section"]
            for req in requests
            if isinstance(req, dict)
            and isinstance(req.get("section"), str)
            and req["section"] in SECTIONS
        ]
        print(encode(names), file=log, flush=True)
        return {"content": [{"type": "text", "text": encode(answer)}]}
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return {
            "isError": True,
            "content": [
                {
                    "type": "text",
                    "text": "Invalid batch. Supply requests with 1–8 ledger queries.",
                }
            ],
        }


def respond(message, ledger, log):
    if not isinstance(message, dict):
        return {"id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in message:
        return None
    method, params = message.get("method"), message.get("params", {})
    reply = {"id": message["id"]}
    if not isinstance(params, dict):
        reply["error"] = {"code": -32602, "message": "Invalid parameters"}
    elif method == "initialize":
        reply["result"] = {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "rive", "version": "1"},
        }
    elif method in ("ping", "server/discover"):
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": [TOOL]}
    elif method == "tools/call" and params.get("name") == NAME:
        reply["result"] = _call(params, ledger, log)
    else:
        reply["error"] = {"code": -32601, "message": "Unknown method or tool"}
    return reply


def serve(path):
    with (
        path.with_name("operands.jsonl").open("w", encoding="utf-8") as operands,
        path.with_name("reads.jsonl").open("a", encoding="utf-8") as log,
    ):
        counter = 0
        remaining = 100_000

        def register(name, fields):
            nonlocal counter, remaining
            if len(fields) > remaining:
                return None
            remaining -= len(fields)
            counter += 1
            key = f"total{counter}.{name}"
            print(encode([key, fields]), file=operands, flush=True)
            return "{{" + key + "}}"

        ledger = queries.Ledger(json.loads(path.read_bytes()), register)
        stream = sys.stdin.buffer
        while line := stream.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(MAX_LINE + 1)
                reply = {
                    "id": None,
                    "error": {"code": -32600, "message": "Request too large"},
                }
            else:
                try:
                    reply = respond(json.loads(line), ledger, log)
                except (ValueError, RecursionError):
                    reply = {
                        "id": None,
                        "error": {"code": -32700, "message": "Invalid JSON"},
                    }
            if reply is not None:
                sys.stdout.buffer.write(
                    encode({"jsonrpc": "2.0", **reply}).encode() + b"\n"
                )
                sys.stdout.buffer.flush()


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
