package com.hospital.medical.admin.integration.python;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.MediaType;
import org.springframework.http.client.MultipartBodyBuilder;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.util.UriComponentsBuilder;

import com.fasterxml.jackson.databind.JsonNode;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.integration.python.dto.TerminologyCatalog;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlan;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlanRequest;

/**
 * Client for the Python service's token-protected internal API. Java never
 * writes clinical tables from here; it receives a stateless payload and
 * persists it through {@code ClinicalPersistenceService}.
 */
@Service
public class PythonServiceClient {

    private final RestClient restClient;

    public PythonServiceClient(RestClient pythonRestClient) {
        this.restClient = pythonRestClient;
    }

    /**
     * Public liveness endpoint. Used by the system status page.
     */
    public Map<String, Object> health() {
        try {
            Map<String, Object> body = restClient.get()
                    .uri("/health")
                    .retrieve()
                    .body(Map.class);
            return body == null ? Map.of() : body;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    /**
     * Readiness endpoint checks MySQL and ICD-11. A 503 still carries a JSON
     * body, so use exchange() instead of retrieve() to keep it.
     */
    public Map<String, Object> readiness() {
        try {
            Map<String, Object> body = restClient.get()
                    .uri("/health/ready")
                    .exchange((request, response) -> response.bodyTo(Map.class));
            return body == null ? Map.of() : body;
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        } catch (RestClientException exception) {
            throw new PythonServiceException(
                    502, "Python readiness failed: " + exception.getMessage()
            );
        }
    }

    /**
     * Token-protected liveness endpoint with stateless/contract information.
     */
    public Map<String, Object> internalHealth() {
        try {
            Map<String, Object> body = restClient.get()
                    .uri("/internal/v1/health")
                    .retrieve()
                    .body(Map.class);
            return body == null ? Map.of() : body;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    /**
     * Ask Python to validate one terminology review decision and return the
     * exact row values Java must write. Python never touches MySQL here.
     */
    public TerminologyDecisionPlan terminologyDecisionPlan(
            TerminologyDecisionPlanRequest request
    ) {
        try {
            TerminologyDecisionPlan plan = restClient.post()
                    .uri("/internal/v1/terminology/decision-plan")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(request)
                    .retrieve()
                    .body(TerminologyDecisionPlan.class);
            if (plan == null) {
                throw new PythonServiceException(
                        502, "empty response from Python decision plan"
                );
            }
            return plan;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    /**
     * Fetch the full terminology catalog. Java owns the MySQL import.
     */
    public TerminologyCatalog terminologyCatalog() {
        try {
            TerminologyCatalog catalog = restClient.get()
                    .uri("/internal/v1/terminology/catalog")
                    .retrieve()
                    .body(TerminologyCatalog.class);
            if (catalog == null) {
                throw new PythonServiceException(
                        502, "empty terminology catalog from Python"
                );
            }
            return catalog;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    /**
     * Upload one PDF to the stateless extraction endpoint. The response is a
     * full Java-facing payload and is persisted by the caller.
     */
    public ExtractionPayload extract(
            byte[] content,
            String fileName,
            String contentType,
            String mode,
            Boolean bpLlm,
            JsonNode learnedTerms,
            JsonNode manualChanges
    ) {
        MultipartBodyBuilder body = new MultipartBodyBuilder();
        body.part("file", new ByteArrayResource(content) {
            @Override
            public String getFilename() {
                return fileName;
            }
        }).contentType(mediaType(contentType));
        body.part("learned_terms", jsonArray(learnedTerms));
        body.part("manual_changes", jsonArray(manualChanges));

        UriComponentsBuilder uri = UriComponentsBuilder.fromPath("/internal/v1/extract");
        if (mode != null && !mode.isBlank()) {
            uri.queryParam("mode", mode);
        }
        if (bpLlm != null) {
            uri.queryParam("bp_llm", bpLlm);
        }

        try {
            ExtractionPayload payload = restClient.post()
                    .uri(uri.build().toUriString())
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(body.build())
                    .retrieve()
                    .body(ExtractionPayload.class);
            if (payload == null) {
                throw new PythonServiceException(502, "empty response from Python extraction");
            }
            return payload;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    /**
     * Rebuild report rows from an archived raw payload plus active manual
     * changes and learned terminology. This call must never touch MySQL.
     */
    public ExtractionPayload rebuild(
            JsonNode raw,
            String rawText,
            String fileName,
            String pdfPath,
            JsonNode learnedTerms,
            JsonNode manualChanges
    ) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("raw", raw == null ? Map.of() : raw);
        body.put("raw_text", rawText == null ? "" : rawText);
        body.put("file_name", fileName == null ? "" : fileName);
        body.put("pdf_path", pdfPath == null ? "" : pdfPath);
        body.put("learned_terms", learnedTerms == null ? List.of() : learnedTerms);
        body.put("manual_changes", manualChanges == null ? List.of() : manualChanges);

        try {
            ExtractionPayload payload = restClient.post()
                    .uri("/internal/v1/rebuild")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .body(ExtractionPayload.class);
            if (payload == null) {
                throw new PythonServiceException(502, "empty response from Python rebuild");
            }
            return payload;
        } catch (RestClientResponseException exception) {
            throw new PythonServiceException(
                    exception.getStatusCode().value(),
                    exception.getResponseBodyAsString()
            );
        } catch (ResourceAccessException exception) {
            throw new PythonServiceException(
                    502, "Python service unavailable: " + exception.getMessage()
            );
        }
    }

    private MediaType mediaType(String contentType) {
        if (contentType == null || contentType.isBlank()) {
            return MediaType.APPLICATION_PDF;
        }
        try {
            return MediaType.parseMediaType(contentType);
        } catch (IllegalArgumentException exception) {
            return MediaType.APPLICATION_PDF;
        }
    }

    private String jsonArray(JsonNode node) {
        return node == null ? "[]" : node.toString();
    }
}
