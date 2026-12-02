import json

from src.subdomain_provision import InfraiClient, ReleaseOperation, BuildEvent, provision_release


class Response:
    status = 200
    headers = {}

    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_release_uses_zone_id_and_signs_tenant_asset():
    calls = []

    def opener(request):
        calls.append((request.method, request.full_url, json.loads(request.data) if request.data else None))
        if request.full_url.endswith("/dns/domain/add"):
            return Response({"ok": True, "data": {"zone_id": "zone-7"}})
        if request.full_url.endswith("/dns/record/upsert"):
            return Response({"ok": True, "data": {"record_id": "record-7"}})
        return Response({"ok": True, "data": {"url": "https://assets.example/signed"}})

    client = InfraiClient("from-env", opener=opener)
    diagnostic, url = provision_release(
        client, ReleaseOperation("ledger", BuildEvent("b-9", "abc"), "edge.example.com"), "releases"
    )

    assert diagnostic.hostname == "ledger.dev.example.com"
    assert diagnostic.checks == ["zone_id acquired", "CNAME published", "release asset signed"]
    assert url.endswith("signed")
    assert calls[1][2]["zone_id"] == "zone-7"
    assert "/storage/object/presign/releases/ledger%2Fb-9%2Findex.html" in calls[2][1]
