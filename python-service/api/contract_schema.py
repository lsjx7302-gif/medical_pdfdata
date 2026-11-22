"""Build a deterministic snapshot of the internal API contract.

The full OpenAPI document contains environment-dependent fields (servers,
public version) and public routes. The snapshot keeps only ``/internal/*``
paths and the schemas they reference, so a committed file can be compared in
CI and consumed by the Java contract test.
"""

INTERNAL_PREFIX = "/internal/"
CONTRACT_INFO_VERSION = "internal-v1"
_SCHEMA_REF_PREFIX = "#/components/schemas/"


def _collect_refs(node, schemas, found):
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith(_SCHEMA_REF_PREFIX):
            name = ref[len(_SCHEMA_REF_PREFIX):]
            if name not in found:
                found.add(name)
                _collect_refs(schemas.get(name, {}), schemas, found)
        for value in node.values():
            _collect_refs(value, schemas, found)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, schemas, found)


def build_internal_contract(openapi_schema):
    schemas = (openapi_schema.get("components") or {}).get("schemas") or {}
    paths = {
        path: payload
        for path, payload in (openapi_schema.get("paths") or {}).items()
        if path.startswith(INTERNAL_PREFIX)
    }

    used = set()
    for payload in paths.values():
        _collect_refs(payload, schemas, used)

    return {
        "openapi": openapi_schema.get("openapi", "3.1.0"),
        "info": {
            "title": (openapi_schema.get("info") or {}).get("title", ""),
            "version": CONTRACT_INFO_VERSION,
        },
        "paths": paths,
        "components": {
            "schemas": {name: schemas[name] for name in sorted(used) if name in schemas}
        },
    }
