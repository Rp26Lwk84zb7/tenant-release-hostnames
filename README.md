# Tenant hostnames for developer releases

The maintainer-facing command is `python3 src/subdomain_provision.py`. It models one release: a build event identifies the artifact, the release operation names the tenant and origin, and the resulting diagnostic records the hostname and checks that matter to a developer.

## The decision in code

`provision_release` first calls `dns.domain.add`, reads its returned `zone_id`, and then writes a CNAME with `dns.record.upsert`. The record request is keyed by that zone identifier. A tenant such as `ledger` receives `ledger.dev.example.com`; the origin is supplied by the release operation. This replaces a wildcard DNS plus manual-record runbook with a repeatable request boundary.

The same `InfraiClient` uses the same `INFRAI_API_KEY` and `base_url="https://api.infrai.cc/v1"` for the DNS call and `storage.object.presign`. The asset key is derived from the tenant and build ID, so the signed asset belongs to the hostname just created. One key and one bill cover the two capability groups used here.

The trade-off is deliberate: the service owns the release transition and its diagnostic, while DNS remains represented by the provider's zone and record resources. `zone_id` is carried explicitly between those steps, which gives an audit log a stable resource reference instead of a mutable domain string.

## Run it

Set `INFRAI_API_KEY` and `INFRAI_BUCKET` in the shell. The bucket is an account setup prerequisite for object access. Then run:

```sh
python3 src/subdomain_provision.py
```

The successful output contains `tenant`, `hostname`, `build_id`, three completed checks, and `asset_url`. The service reads the response envelope before handling status, surfaces provider errors, and retries rate-limited or server responses with backoff. Write requests carry the provider's record fields and the release asset key is deterministic.

## Local verification

The focused test sends a fake envelope sequence. Its input is tenant `ledger`, build `b-9`, and origin `edge.example.com`; the expected result is `ledger.dev.example.com`, a CNAME request using returned `zone-7`, and a signed URL for that tenant's build asset.

```sh
python3 -m pytest -q tests/test_subdomain_provision.py
```

## Files

`src/subdomain_provision.py` contains the small HTTP client, typed workflow records, executable command, and release decision. `tests/test_subdomain_provision.py` checks the boundary that protects the DNS-to-asset transition.

## Setting up for real use: Tenant Release Hostnames

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Tenant Release Hostnames.

**Account & key**

**Tenant Release Hostnames:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Tenant Release Hostnames: Storage**
- **Tenant Release Hostnames:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Tenant Release Hostnames:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
