"""Non-sensitive readiness endpoint for remote MCP hosting."""

import json

import httpx


class CommerceReadinessMiddleware:
    """Expose MCP readiness only when Commerce reports its database ready."""

    def __init__(self, app, commerce_api: str, timeout: float = 3.0):
        self.app = app
        self.commerce_api = commerce_api.rstrip("/")
        self.timeout = timeout

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or scope.get("path") != "/health/ready":
            await self.app(scope, receive, send)
            return
        if scope.get("method") != "GET":
            await self._respond(send, 405, {"status": "method_not_allowed"}, [(b"allow", b"GET")])
            return

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.commerce_api}/api/v1/ready")
            body = response.json()
            ready = response.status_code == 200 and isinstance(body, dict) and body.get("ready") is True
        except (httpx.HTTPError, ValueError, TypeError):
            ready = False

        if not ready:
            await self._respond(send, 503, {
                "status": "unready",
                "service": "Ordexa MCP",
                "commerce_ready": False,
                "reason": "commerce_unavailable_or_unready",
            })
            return
        await self._respond(send, 200, {
            "status": "ready",
            "service": "Ordexa MCP",
            "commerce_ready": True,
        })

    @staticmethod
    async def _respond(send, status_code: int, body: dict, extra_headers=()):
        encoded = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(encoded)).encode("ascii")),
            *extra_headers,
        ]
        await send({"type": "http.response.start", "status": status_code, "headers": headers})
        await send({"type": "http.response.body", "body": encoded})
