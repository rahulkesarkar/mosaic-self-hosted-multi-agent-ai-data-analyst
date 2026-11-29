from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from mcp import Client, StdioServerParameters
from pydantic import BaseModel, ConfigDict, Field

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import OllamaMCPAgent
from multi_agent_ai_data_analyst.auth import (
    authentication_required,
    require_auth,
    validate_auth_configuration,
)

logger = logging.getLogger(__name__)

REQUIRED_TOOLS = {
    "search_business_knowledge",
    "execute_readonly_sql",
}


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=8, max_length=2000)
    force_general_sql: bool = False


@asynccontextmanager
async def lifespan(application: FastAPI):
    validate_auth_configuration()
    application.state.analysis_semaphore = asyncio.Semaphore(1)
    application.state.auth_attempts = {}
    application.state.auth_lock = asyncio.Lock()
    yield


app = FastAPI(
    title="Self-Hosted Multi-Agent AI Data Analyst",
    description="Local-first, evidence-verified business analytics API.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "multi-agent-ai-data-analyst",
    }


@app.get("/api/v1/auth/status")
async def auth_status() -> dict[str, bool]:
    return {"auth_required": authentication_required()}


@app.post("/api/v1/auth/login", dependencies=[Depends(require_auth)])
async def auth_login() -> dict[str, bool]:
    return {
        "authenticated": True,
        "auth_required": authentication_required(),
    }


@app.post("/api/v1/analyze", dependencies=[Depends(require_auth)])
async def analyze(request: AnalysisRequest) -> dict:
    semaphore = getattr(app.state, "analysis_semaphore", None)
    if semaphore is None:
        raise HTTPException(
            status_code=503,
            detail="Application lifespan has not been initialized.",
        )

    root = Path(__file__).resolve().parents[2]
    server_script = root / "scripts" / "run_mcp_server.py"

    if not server_script.is_file():
        raise HTTPException(
            status_code=503,
            detail="The MCP server entry point is unavailable.",
        )

    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        cwd=str(root),
    )

    if semaphore.locked():
        raise HTTPException(
            status_code=429,
            detail="An analysis is already running. Please retry after it finishes.",
            headers={"Retry-After": "60"},
        )

    async with semaphore:
        try:
            llm = OllamaMCPAgent(timeout=240.0)

            async with Client(parameters) as client:
                discovered = await client.list_tools()
                available_tools = {tool.name for tool in discovered.tools}
                missing_tools = REQUIRED_TOOLS - available_tools

                if missing_tools:
                    raise RuntimeError(
                        "Required MCP tools unavailable: "
                        + ", ".join(sorted(missing_tools))
                    )

                state = await run_multi_agent_workflow(
                    request.question,
                    llm,
                    client,
                    thread_id=f"api-{uuid4()}",
                    force_general_sql=request.force_general_sql,
                )

            analysis = state.get("analysis", {})
            decision = state.get("sql_decision", {})
            evidence = state.get("evidence", {})
            result = evidence.get("result", {})
            verification = state.get("verification", {})

            if not isinstance(analysis, dict):
                analysis = {}
            if not isinstance(decision, dict):
                decision = {}
            if not isinstance(evidence, dict):
                evidence = {}
            if not isinstance(result, dict):
                result = {}
            if not isinstance(verification, dict):
                verification = {}

            workflow_completed = state.get("last_agent") == "finalizer"
            workflow_success = (
                workflow_completed and verification.get("approved") is True
            )

            rows = result.get("rows", [])
            if not isinstance(rows, list):
                rows = []

            row_count = result.get("row_count")
            if type(row_count) is not int:
                row_count = len(rows)

            return {
                "status": (
                    "completed"
                    if workflow_success
                    else "not_verified"
                    if workflow_completed
                    else "incomplete"
                ),
                "workflow_completed": workflow_completed,
                "workflow_success": workflow_success,
                "question": request.question,
                "analysis": {
                    "summary": analysis.get("summary"),
                    "findings": analysis.get("findings", []),
                    "limitations": analysis.get("limitations", []),
                    "follow_up_query": analysis.get("follow_up_query", ""),
                },
                "sql": {
                    "submitted": result.get("submitted_sql") or decision.get("sql"),
                    "executed": result.get("executed_sql"),
                    "has_explicit_limit": result.get("sql_has_explicit_limit"),
                    "applied_row_limit": result.get("applied_row_limit"),
                },
                "data": {
                    "columns": result.get("columns", []),
                    "rows": rows[:50],
                    "row_count": row_count,
                    "preview_truncated": row_count > 50,
                },
                "verification": {
                    "approved": verification.get("approved", False),
                    "model_approved": verification.get("model_approved", False),
                    "sql_limit_provenance_valid": verification.get(
                        "sql_limit_provenance_valid", False
                    ),
                    "deterministic_evidence_check": verification.get(
                        "deterministic_evidence_check", False
                    ),
                    "aggregate_count_contract_valid": verification.get(
                        "aggregate_count_contract_valid", False
                    ),
                    "unsupported_claims": verification.get("unsupported_claims", []),
                    "missing_evidence": verification.get("missing_evidence", []),
                    "notes": verification.get("verification_notes", ""),
                },
                "agent_trace": state.get("agent_trace", []),
            }

        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Analysis workflow failed")
            raise HTTPException(
                status_code=502,
                detail="The analysis workflow could not be completed.",
            ) from exc


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


@app.get("/", include_in_schema=False)
async def frontend_index():
    index_file = FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        raise HTTPException(
            status_code=503,
            detail="The production frontend has not been built.",
        )
    return FileResponse(index_file)


@app.get("/{asset_path:path}", include_in_schema=False)
async def frontend_asset(asset_path: str):
    frontend_root = FRONTEND_DIST.resolve()
    requested_file = (frontend_root / asset_path).resolve()

    if not requested_file.is_relative_to(frontend_root):
        raise HTTPException(status_code=404, detail="Frontend asset not found.")

    if not requested_file.is_file():
        raise HTTPException(status_code=404, detail="Frontend asset not found.")

    return FileResponse(requested_file)


@app.middleware("http")
async def add_baseline_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    return response
