"""Minimal MCP server (JSON-RPC 2.0 over stdio, no dependencies) so an agent you already pay for (Claude Code, Codex)
can research the Night Desk disk: read-only SQL, per-company research packets, the latest brief, and the verifier.
No API key and no LLM here: the agent brings the reasoning, the disk brings the evidence."""
import json, sys
from . import archil_io as A
from .brief_archive import read_archive

TOOLS = [
    {"name": "nd_query", "description": "Read-only SQL (single SELECT) over the Night Desk SQLite index. Tables: filings, snapshots, history, facts, insider, claims, runs; views v_latest_consensus, v_insider_buys.",
     "inputSchema": {"type": "object", "properties": {"sql": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["sql"]}},
    {
        "name": "nd_packet",
        "description": ("Research packet for one watchlist ticker, including citations for filings and "
                        "verified transcript pages. Optional time filters apply to EPS, transcripts and EDGAR acceptance."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "as_of": {"type": "string", "description": "ISO 8601 timestamp with UTC offset for the historical packet"},
                "eps_as_of": {"type": "string", "description": "ISO 8601 timestamp with UTC offset for EPS observations"},
                "transcripts_as_of": {"type": "string", "description": "ISO 8601 timestamp with UTC offset for publisher availability"},
                "filings_as_of": {"type": "string", "description": "ISO 8601 timestamp with UTC offset for EDGAR acceptance"},
            },
            "required": ["ticker"],
        },
    },
    {"name": "nd_brief", "description": "The latest archived overnight brief (markdown with evidence stamps).", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "nd_read", "description": "Read lines of an evidence file on the disk (path relative to the disk root, e.g. corpus/NVDA/filings/<acc>.txt) so you can quote the source yourself.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "from_line": {"type": "integer"}, "to_line": {"type": "integer"}}, "required": ["path", "from_line"]}},
    {"name": "nd_verify", "description": "Re-verify every archived claim against the disk (hashes + re-derivation). Returns ok and any dropped claims.", "inputSchema": {"type": "object", "properties": {}}},
]


def call(d, name, args):
    from . import cli
    if name == "nd_query":
        return cli.run_query(d, args["sql"], int(args.get("limit", 200)))
    if name == "nd_packet":
        return cli.get_packet(d, args["ticker"], args.get("eps_as_of"),
                              args.get("transcripts_as_of"), args.get("filings_as_of"), as_of=args.get("as_of"))
    if name == "nd_brief":
        archive = read_archive(lambda key: A.read_optional_object(d, key))
        if archive is None:
            return {"brief": None, "file": None}
        return {"brief": archive["brief"].decode("utf-8"), "file": archive["path"]}
    if name == "nd_read":
        path = args["path"]
        if ".." in path or path.startswith("/") or not path.split("/")[0] in ("corpus", "earnings", "briefs", "notebook"):
            return {"ok": False, "error": "path must be inside corpus/, earnings/, briefs/ or notebook/"}
        a, b = int(args["from_line"]), min(int(args.get("to_line", args["from_line"])), int(args["from_line"]) + 200)
        txt = A.read(d, path)
        if txt is None:
            return {"ok": False, "error": "no such file"}
        return {"ok": True, "lines": {i: l for i, l in enumerate(txt.splitlines(), 1) if a <= i <= b}}
    if name == "nd_verify":
        A.deploy(d)
        return A.run_remote(d, "verify")
    return {"ok": False, "error": f"unknown tool {name}"}


def serve(disk_name=None):
    A.load_env()
    d = A.connect(disk_name, create=False)
    for line in sys.stdin:
        if not line.strip():
            continue
        m = json.loads(line)
        rid, method = m.get("id"), m.get("method")
        if rid is None:  # notification
            continue
        if method == "initialize":
            res = {"protocolVersion": m["params"].get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}}, "serverInfo": {"name": "night-desk", "version": "1.0"}}
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            try:
                out = call(d, m["params"]["name"], m["params"].get("arguments", {}))
                res = {"content": [{"type": "text", "text": json.dumps(out, indent=1)[:200000]}]}
            except Exception as e:
                res = {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}
        else:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}) + "\n"); sys.stdout.flush(); continue
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}) + "\n"); sys.stdout.flush()
