"""OpenAPI parser — port of SmartTestGen parsers/SwaggerParserSkill.ts.

swagger-parser (npm) -> prance ResolvingParser (PyPI). Same graceful-degradation
contract: on parse failure, return an empty APIContext and continue.
"""

from __future__ import annotations

from testforge_core.logging import log
from testforge_core.models import APIContext, APIEndpoint, APIParameter

_METHODS = ("get", "post", "put", "delete", "patch")


def parse(spec_path_or_url: str) -> APIContext:
    try:
        from prance import ResolvingParser

        parser = ResolvingParser(spec_path_or_url, backend="openapi-spec-validator", strict=False)
        spec = parser.specification
    except Exception as exc:  # matches TS behavior: warn + empty context
        log.warning(f"OpenAPI parse failed ({exc}). Using empty API context.")
        return APIContext(base_url="http://localhost:8080")

    context = APIContext(base_url=_extract_base_url(spec), endpoints=_extract_endpoints(spec))
    log.info(f"Parsed {len(context.endpoints)} endpoints from OpenAPI spec")
    return context


def _extract_base_url(spec: dict) -> str:
    servers = spec.get("servers") or []
    if servers:
        return servers[0].get("url", "http://localhost:8080")
    host = spec.get("host", "localhost")
    base_path = spec.get("basePath", "")
    return f"http://{host}{base_path}"


def _extract_endpoints(spec: dict) -> list[APIEndpoint]:
    endpoints: list[APIEndpoint] = []
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in _METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            endpoints.append(
                APIEndpoint(
                    method=method.upper(),  # type: ignore[arg-type]
                    path=path,
                    summary=op.get("summary"),
                    request_body=_request_body_schema(op),
                    responses=op.get("responses") or {},
                    parameters=[
                        APIParameter.model_validate(p)
                        for p in op.get("parameters") or []
                        if isinstance(p, dict) and p.get("in") in ("query", "path", "header")
                    ],
                )
            )
    return endpoints


def _request_body_schema(op: dict) -> dict | None:
    content = (op.get("requestBody") or {}).get("content") or {}
    json_body = content.get("application/json") or {}
    schema = json_body.get("schema") or {}
    return schema.get("properties")
