"""The company tools over the Model Context Protocol, at /mcp.

Every request carries the user's own access token, which the auth service checks
exactly as for the other routes. The server keeps no session between requests.
"""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from mcp import types
from mcp.server import Server, ServerRequestContext
from mcp.server.transport_security import TransportSecuritySettings
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal
from pydantic import ValidationError

from app import tools
from app.database import get_database
from app.embeddings import Embedder, get_embedder
from app.llm import LLMSettings, get_llm_settings
from app.reranking import Reranker, get_reranker
from app.screening import reader
from app.security.guard import Guard, get_guard
from app.security.pii import Redactor, get_redactor

log = logging.getLogger("plumarc.tools")
router = APIRouter()
_CONTEXT = "plumarc.tools"

# Refuses requests aimed at this server by a web page using another host name.
_HOSTS = TransportSecuritySettings(
    allowed_hosts=["127.0.0.1:*", "localhost:*", "backend:*"],
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*"],
)


async def _list_tools(
    request: ServerRequestContext, _: types.PaginatedRequestParams | None
) -> types.ListToolsResult:
    context: tools.Context = request.request.scope[_CONTEXT]
    return types.ListToolsResult(
        tools=[
            types.Tool(
                name=tool.name,
                description=tool.description,
                input_schema=tool.arguments.model_json_schema(),
                annotations=types.ToolAnnotations(
                    read_only_hint=not tool.writes, destructive_hint=False
                ),
            )
            for tool in tools.permitted(context.principal)
        ]
    )


def _reply(text: str, data: dict | None = None, *, error: bool = False) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        structured_content=data,
        is_error=error,
    )


def _call(context: tools.Context, name: str, arguments: dict) -> types.CallToolResult:
    try:
        outcome = tools.run(context, name, arguments)
    except tools.ToolError as error:
        return _reply(str(error), error=True)
    except ValidationError as error:
        # Where and why, without repeating what was sent.
        problems = [
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()
        ]
        return _reply("Invalid arguments. " + "; ".join(problems), error=True)
    except Exception as error:  # database or model trouble: no details leave the server
        log.error("Tool failed: %s", type(error).__name__)
        return _reply("The tool is unavailable", error=True)
    if isinstance(outcome, tools.PendingAction):
        text = f"Not done yet. {outcome.summary}. The user must confirm it on the Ask page"
        return _reply(text, {"status": "confirmation_required", "action_id": str(outcome.id)})
    return _reply(json.dumps(outcome.data, ensure_ascii=False), outcome.data)


async def _call_tool(
    request: ServerRequestContext, params: types.CallToolRequestParams
) -> types.CallToolResult:
    context: tools.Context = request.request.scope[_CONTEXT]
    return await anyio.to_thread.run_sync(_call, context, params.name, params.arguments or {})


server = Server("plumarc", on_list_tools=_list_tools, on_call_tool=_call_tool)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """A fresh protocol handler for each run of the API."""
    handler = server.streamable_http_app(
        stateless_http=True, json_response=True, transport_security=_HOSTS
    )
    async with handler.router.lifespan_context(handler):
        app.state.mcp = handler
        try:
            yield
        finally:
            app.state.mcp = None


class _HandOver(Response):
    """Lets the protocol handler write the response itself."""

    def __init__(self, handler) -> None:
        super().__init__()
        self._handler = handler

    async def __call__(self, scope, receive, send) -> None:
        await self._handler(scope, receive, send)


@router.api_route("/mcp", methods=["GET", "POST", "DELETE"])
def mcp_endpoint(
    request: Request,
    principal: Principal = Depends(reader),  # refused before the protocol is read
    db: Database = Depends(get_database),
    guard: Guard = Depends(get_guard),
    embedder: Embedder = Depends(get_embedder),
    reranker: Reranker = Depends(get_reranker),
    redactor: Redactor = Depends(get_redactor),
    settings: LLMSettings = Depends(get_llm_settings),
) -> Response:
    handler = getattr(request.app.state, "mcp", None)
    if handler is None:
        return Response(status_code=503)
    services = tools.Services(guard, embedder, reranker, redactor, settings.llm_allow_restricted)
    request.scope[_CONTEXT] = tools.Context(principal, db, outside=services)
    return _HandOver(handler)
