import json
import re
import urllib.error
import urllib.parse
import urllib.request

from config.settings import get_env


class ICDAPIClient:
    """Small client for the local WHO ICD-API container.

    The local container does not require OAuth2. Calls fail closed so the
    extraction pipeline can still run when Docker is unavailable.
    """

    # A pipeline run builds one client per document, so a per-instance flag
    # would re-pay the failed connection for every file. Share the verdict
    # process-wide: a refused connection to a local service is not transient,
    # and each attempt costs seconds before it times out.
    _service_available = True

    def __init__(
        self,
        base_url=None,
        release_id=None,
        linearization="mms",
        language="zh",
        timeout=4,
        enabled=None,
    ):
        self.base_url = (base_url or get_env("ICD_API_BASE_URL", "http://localhost:8000")).rstrip("/")
        if self.base_url.endswith("/icd"):
            self.base_url = self.base_url[:-4]
        self.release_id = release_id or get_env("ICD_API_RELEASE_ID", "2026-01")
        self.linearization = get_env("ICD_API_LINEARIZATION", linearization)
        self.language = get_env("ICD_API_LANGUAGE", language)
        self.timeout = float(get_env("ICD_API_TIMEOUT_SECONDS", timeout))
        if enabled is None:
            env_enabled = get_env("ICD_API_ENABLED", "true")
            enabled = str(env_enabled).lower() not in {"0", "false", "no", "off"}
        self.enabled = enabled
        self._cache = {}

    def search_diagnosis(self, term, limit=5):
        term = str(term or "").strip()
        if not self.enabled or not term:
            return self._empty_result(term, status="disabled" if not self.enabled else "empty_query")
        cache_key = (term, int(limit), self.language, self.release_id, self.linearization)
        if cache_key in self._cache:
            return self._cache[cache_key]

        result = self._search(term, limit=limit, use_flexisearch=False)
        if not result.get("candidates"):
            result = self._search(term, limit=limit, use_flexisearch=True)
        self._cache[cache_key] = result
        return result

    def _search(self, term, limit=5, use_flexisearch=False):
        if not ICDAPIClient._service_available:
            return self._empty_result(term, status="unavailable", error="icd-api unreachable")
        params = {
            "q": term,
            "flatResults": "true",
            "highlightingEnabled": "false",
            "medicalCodingMode": "true",
            "useFlexisearch": "true" if use_flexisearch else "false",
        }
        path = f"/icd/release/11/{self.release_id}/{self.linearization}/search"
        try:
            payload = self._get_json(path, params)
        except Exception as exc:
            return self._empty_result(term, status="error", error=str(exc))

        candidates = [
            self._entity_to_candidate(entity)
            for entity in payload.get("destinationEntities", [])[: int(limit)]
        ]
        candidates = [candidate for candidate in candidates if candidate.get("code")]
        return {
            "source": "WHO ICD-API local",
            "base_url": self.base_url,
            "release_id": self.release_id,
            "linearization": self.linearization,
            "language": self.language,
            "query": term,
            "status": "ok",
            "use_flexisearch": use_flexisearch,
            "selected": candidates[0] if candidates else None,
            "candidates": candidates,
            "error": payload.get("errorMessage") if payload.get("error") else "",
        }

    def _get_json(self, path, params=None):
        query = urllib.parse.urlencode(params or {})
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{query}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "Accept-Language": self.language,
                "API-Version": "v2",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError:
            # The service answered, so it is reachable; only this call failed.
            raise
        except Exception:
            ICDAPIClient._service_available = False
            raise

    @staticmethod
    def _text(value):
        if isinstance(value, dict):
            value = value.get("@value") or value.get("value") or value.get("label") or ""
        value = str(value or "")
        return re.sub(r"<[^>]+>", "", value).strip()

    def _entity_to_candidate(self, entity):
        matches = []
        for match in entity.get("matchingPVs", []) or []:
            matches.append({
                "property": match.get("propertyId", ""),
                "label": self._text(match.get("label", "")),
                "score": round(float(match.get("score") or 0), 6),
                "important": bool(match.get("important")),
                "foundation_uri": match.get("foundationUri", ""),
            })
        score = entity.get("score")
        if score is None and matches:
            score = max(match["score"] for match in matches)
        return {
            "system": "ICD-11-MMS",
            "code": entity.get("theCode") or entity.get("code") or "",
            "title": self._text(entity.get("title", "")),
            "linearization_uri": entity.get("id") or entity.get("@id") or "",
            "stem_id": entity.get("stemId", ""),
            "foundation_uri": (
                matches[0]["foundation_uri"]
                if matches else entity.get("foundationUri", "")
            ),
            "chapter": entity.get("chapter", ""),
            "score": round(float(score or 0), 6),
            "is_leaf": bool(entity.get("isLeaf")),
            "is_residual_unspecified": bool(entity.get("isResidualUnspecified")),
            "is_residual_other": bool(entity.get("isResidualOther")),
            "title_is_search_result": bool(entity.get("titleIsASearchResult")),
            "matching_terms": matches,
        }

    def _empty_result(self, term, status="unavailable", error=""):
        return {
            "source": "WHO ICD-API local",
            "base_url": self.base_url,
            "release_id": self.release_id,
            "linearization": self.linearization,
            "language": self.language,
            "query": term,
            "status": status,
            "selected": None,
            "candidates": [],
            "error": error,
        }
