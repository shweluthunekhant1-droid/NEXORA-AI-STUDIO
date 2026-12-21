"""NEXORA stateless MCP gateway.

The existing API auth middleware protects this router. In Supabase account
mode, callers must provide their own Supabase access token as Bearer auth;
project queries remain owner-scoped by the existing persistence adapter.
No paid-generation or destructive tools are exposed here.
"""
import json
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

router = APIRouter()

TOOLS = [
    {
        "name": "checkStudioHealth",
        "description": "Check whether NEXORA Studio is online.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "listProjects",
        "description": "List projects belonging to the authenticated NEXORA account.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "getProject",
        "description": "Read one project owned by the authenticated NEXORA account.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string", "format": "uuid"}},
            "required": ["project_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "createProject",
        "description": "Create a project in the authenticated NEXORA account. This does not start paid media generation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 100},
                "idea": {"type": "string", "minLength": 1, "maxLength": 3000},
                "language": {"type": "string", "default": "en"},
            },
            "required": ["title", "idea"],
            "additionalProperties": False,
        },
    },
]

def _rpc_error(request_id, code, message):
    return JSONResponse({"jsonrpc": "2.0", "id": request_id,
                         "error": {"code": code, "message": message}})

@router.post("/mcp")
async def mcp_endpoint(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return _rpc_error(None, -32700, "Invalid JSON.")
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _rpc_error(payload.get("id") if isinstance(payload, dict) else None,
                          -32600, "Invalid JSON-RPC request.")
    method = payload.get("method")
    request_id = payload.get("id")
    if method == "notifications/initialized":
        return Response(status_code=202)
    if method == "initialize":
        return JSONResponse({
            "jsonrpc": "2.0", "id": request_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "nexora-ai-studio", "version": "0.4.0"},
                "instructions": "NEXORA project tools. All project operations are scoped to the authenticated account. Paid generation is not exposed.",
            },
        })
    if method == "ping":
        return JSONResponse({"jsonrpc": "2.0", "id": request_id, "result": {}})
    if method == "tools/list":
        return JSONResponse({"jsonrpc": "2.0", "id": request_id,
                             "result": {"tools": TOOLS}})
    if method != "tools/call":
        return _rpc_error(request_id, -32601, "Method not found.")
    params = payload.get("params") or {}
    name = params.get("name")
    args = params.get("arguments") or {}
    try:
        # Import lazily to avoid an app.main <-> router import cycle.
        from app import main
        if name == "checkStudioHealth":
            result = main.health()
        elif name == "listProjects":
            result = main.list_projects()
        elif name == "getProject":
            project_id = args.get("project_id")
            if not isinstance(project_id, str):
                return _rpc_error(request_id, -32602, "project_id is required.")
            result = main.get_project(project_id)
        elif name == "createProject":
            from app.main import ProjectRequest
            title, idea = args.get("title"), args.get("idea")
            if not isinstance(title, str) or not isinstance(idea, str):
                return _rpc_error(request_id, -32602, "title and idea are required.")
            result = main.new_project(ProjectRequest(
                title=title, idea=idea, language=args.get("language", "en")
            ))
        else:
            return _rpc_error(request_id, -32602, "Unknown tool.")
        text = json.dumps(result, ensure_ascii=False, default=str)
        return JSONResponse({
            "jsonrpc": "2.0", "id": request_id,
            "result": {"content": [{"type": "text", "text": text}],
                       "structuredContent": result, "isError": False},
        })
    except Exception as exc:
        # Keep internal exception details and credentials out of MCP responses.
        from fastapi import HTTPException
        if isinstance(exc, HTTPException):
            message = str(exc.detail)
            code = -32004 if exc.status_code == 404 else -32000
        else:
            message, code = "NEXORA operation failed.", -32000
        return JSONResponse({
            "jsonrpc": "2.0", "id": request_id,
            "result": {"content": [{"type": "text", "text": message}],
                       "isError": True},
        })
