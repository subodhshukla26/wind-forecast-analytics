"""Deployment configuration; no application secrets are required."""

import os
from urllib.parse import urlsplit


LOCAL_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def get_cors_origins() -> list[str]:
    """Keep local development available and add explicitly configured origins."""
    origins = list(LOCAL_ORIGINS)
    for value in os.getenv("CORS_ORIGINS", "").split(","):
        origin = value.strip().rstrip("/")
        if not origin:
            continue
        try:
            parsed = urlsplit(origin)
            port = parsed.port
        except ValueError as exc:
            raise ValueError("CORS_ORIGINS contains an invalid origin") from exc
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or "*" in origin
        ):
            raise ValueError("CORS_ORIGINS must contain comma-separated HTTP(S) origins without paths or wildcards")
        # Match the browser's serialization of an Origin header.
        hostname = parsed.hostname
        if ":" in hostname:
            hostname = f"[{hostname}]"
        default_port = 443 if parsed.scheme == "https" else 80
        normalized = f"{parsed.scheme}://{hostname}"
        if port is not None and port != default_port:
            normalized += f":{port}"
        if normalized not in origins:
            origins.append(normalized)
    return origins
