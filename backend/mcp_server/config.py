"""Validated configuration for the remote Streamable HTTP MCP transport."""

import os
from urllib.parse import urlsplit


def remote_http_settings(environ=None):
    """Resolve bind and proxy trust settings without disabling host checks."""
    env = os.environ if environ is None else environ
    host = (env.get("ORDEXA_MCP_HOST") or "0.0.0.0").strip()
    if not host or "/" in host or "*" in host:
        raise RuntimeError("ORDEXA_MCP_HOST must be a bind address.")
    raw_port = env.get("ORDEXA_MCP_PORT") or env.get("PORT") or "8004"
    try:
        port = int(raw_port)
    except (TypeError, ValueError) as error:
        raise RuntimeError("MCP port must be an integer from 1 to 65535.") from error
    if not 1 <= port <= 65535:
        raise RuntimeError("MCP port must be an integer from 1 to 65535.")

    raw_hosts = env.get("ORDEXA_MCP_ALLOWED_HOSTS")
    allowed_hosts = (
        [entry.strip() for entry in raw_hosts.split(",") if entry.strip()]
        if raw_hosts
        else [f"127.0.0.1:{port}", f"localhost:{port}"]
    )
    if not allowed_hosts:
        raise RuntimeError("ORDEXA_MCP_ALLOWED_HOSTS must contain exact trusted hosts.")
    for allowed_host in allowed_hosts:
        parsed = urlsplit(f"//{allowed_host}")
        try:
            port_value = parsed.port
        except ValueError as error:
            raise RuntimeError("ORDEXA_MCP_ALLOWED_HOSTS contains an invalid host.") from error
        if (
            not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
            or "*" in allowed_host
            or (port_value is not None and not 1 <= port_value <= 65535)
        ):
            raise RuntimeError("ORDEXA_MCP_ALLOWED_HOSTS must contain exact hostnames and optional ports.")
    if len(set(allowed_hosts)) != len(allowed_hosts):
        raise RuntimeError("ORDEXA_MCP_ALLOWED_HOSTS must not contain duplicates.")
    return host, port, allowed_hosts
