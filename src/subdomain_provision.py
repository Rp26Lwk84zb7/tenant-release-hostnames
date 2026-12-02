"""Provision a tenant hostname and sign an asset URL for a release."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import quote

import urllib.request
import urllib.error


class InfraiError(RuntimeError):
    def __init__(self, error: dict[str, Any], status: int) -> None:
        self.error = error
        self.status = status
        super().__init__(str(error))


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc/v1",
                 opener: Callable[..., Any] | None = None) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._opener = opener or urllib.request.urlopen

    def request(self, method: str, path: str, body: dict[str, Any] | None = None,
                query: dict[str, str] | None = None) -> dict[str, Any]:
        if self.base_url.endswith("/v1") and path.startswith("/v1/"):
            path = path[3:]
        url = f"{self.base_url}{path}"
        if query:
            url += "?" + "&".join(f"{quote(k)}={quote(v)}" for k, v in query.items())
        payload = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            url, data=payload, method=method,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        for attempt in range(3):
            try:
                with self._opener(request) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except urllib.error.HTTPError as exc:
                status = exc.code
                envelope = json.loads(exc.read().decode())
            if not envelope.get("ok"):
                if status == 429 and attempt < 2:
                    retry_after = int(response.headers.get("Retry-After", "0")) if "response" in locals() else 0
                    time.sleep(max(retry_after, 2 ** attempt))
                    continue
                raise InfraiError(envelope.get("error", {}), status)
            if status >= 500 and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            return envelope
        raise RuntimeError("request retries exhausted")

    def add_domain(self, domain: str) -> dict[str, Any]:
        return self.request("POST", "/v1/dns/domain/add", {"domain": domain})

    def upsert_cname(self, zone_id: str, name: str, content: str) -> dict[str, Any]:
        return self.request("PUT", "/v1/dns/record/upsert", {
            "zone_id": zone_id, "record_type": "CNAME", "name": name,
            "content": content, "ttl": 300, "proxied": False,
        })

    def presign_asset(self, bucket: str, key: str) -> dict[str, Any]:
        return self.request("POST", f"/v1/storage/object/presign/{quote(bucket)}/{quote(key, safe='')}", {
            "op": "get", "expires_seconds": 600,
            "response_disposition": "inline",
        })


@dataclass(frozen=True)
class BuildEvent:
    build_id: str
    commit: str


@dataclass(frozen=True)
class ReleaseOperation:
    tenant: str
    build: BuildEvent
    origin: str


@dataclass
class DeveloperDiagnostic:
    tenant: str
    hostname: str
    build_id: str
    checks: list[str] = field(default_factory=list)


def provision_release(client: InfraiClient, operation: ReleaseOperation, bucket: str) -> tuple[DeveloperDiagnostic, str]:
    hostname = f"{operation.tenant}.dev.example.com"
    domain = "dev.example.com"
    domain_result = client.add_domain(domain)
    zone_id = domain_result.get("data", {}).get("zone_id")
    if not zone_id:
        raise ValueError("dns.domain.add did not return zone_id")
    client.upsert_cname(zone_id, operation.tenant, operation.origin)
    signed = client.presign_asset(bucket, f"{operation.tenant}/{operation.build.build_id}/index.html")
    url = signed.get("data", {}).get("url")
    if not url:
        raise ValueError("storage.object.presign did not return url")
    diagnostic = DeveloperDiagnostic(
        tenant=operation.tenant, hostname=hostname, build_id=operation.build.build_id,
        checks=["zone_id acquired", "CNAME published", "release asset signed"],
    )
    return diagnostic, url


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    client = InfraiClient(key, base_url="https://api.infrai.cc/v1")
    release = ReleaseOperation("acme", BuildEvent("build-1042", "7f3c2a1"), "edge.dev.example.com")
    diagnostic, url = provision_release(client, release, os.environ["INFRAI_BUCKET"])
    print(json.dumps({"diagnostic": diagnostic.__dict__, "asset_url": url}, indent=2))


if __name__ == "__main__":
    main()
