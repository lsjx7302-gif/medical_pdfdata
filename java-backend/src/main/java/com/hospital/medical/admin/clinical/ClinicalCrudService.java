package com.hospital.medical.admin.clinical;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.hospital.medical.admin.manualchange.ManualChangeMapper;
import com.hospital.medical.admin.manualchange.ManualChangeService;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;
import com.hospital.medical.admin.rebuild.RebuildService;

/**
 * Business-facing clinical CRUD. Writes always go through manual_change so a
 * later extraction/rebuild can reapply them; report tables are never edited
 * directly. A rebuild is attempted synchronously unless {@code rebuild=false}.
 */
@Service
public class ClinicalCrudService {

    private final ClinicalQueryMapper queryMapper;
    private final ManualChangeMapper changeMapper;
    private final ManualChangeService manualChangeService;
    private final RebuildService rebuildService;
    private final ObjectMapper objectMapper;

    public ClinicalCrudService(
            ClinicalQueryMapper queryMapper,
            ManualChangeMapper changeMapper,
            ManualChangeService manualChangeService,
            RebuildService rebuildService,
            ObjectMapper objectMapper
    ) {
        this.queryMapper = queryMapper;
        this.changeMapper = changeMapper;
        this.manualChangeService = manualChangeService;
        this.rebuildService = rebuildService;
        this.objectMapper = objectMapper;
    }

    public Map<String, Object> updateBloodPressure(
            String bpId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectBloodPressureById(bpId), "blood pressure"
        );
        return apply("BP", bpId, row, payload, "UPSERT", comment, rebuild, actorId, actorName);
    }

    public Map<String, Object> deleteBloodPressure(
            String bpId, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectBloodPressureById(bpId), "blood pressure"
        );
        return apply("BP", bpId, row, empty(), "DELETE", comment, rebuild, actorId, actorName);
    }

    public Map<String, Object> appendBloodPressure(
            String visitId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        return append("BP", visitId, payload, comment, rebuild, actorId, actorName);
    }

    public Map<String, Object> updateDiagnosis(
            String diagnosisId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectDiagnosisById(diagnosisId), "diagnosis"
        );
        return apply(
                "DIAGNOSIS", diagnosisId, row, payload, "UPSERT",
                comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> deleteDiagnosis(
            String diagnosisId, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectDiagnosisById(diagnosisId), "diagnosis"
        );
        return apply(
                "DIAGNOSIS", diagnosisId, row, empty(), "DELETE",
                comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> appendDiagnosis(
            String visitId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        return append(
                "DIAGNOSIS", visitId, payload, comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> updateLab(
            long labId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectLabById(labId), "lab"
        );
        String sourceFactId = text(row, "source_fact_id");
        if (sourceFactId.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.UNPROCESSABLE_ENTITY,
                    "lab row has no source_fact_id; cannot create a manual change"
            );
        }
        return apply(
                "LAB", sourceFactId, row, payload, "UPSERT",
                comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> deleteLab(
            long labId, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectLabById(labId), "lab"
        );
        String sourceFactId = text(row, "source_fact_id");
        if (sourceFactId.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.UNPROCESSABLE_ENTITY,
                    "lab row has no source_fact_id; cannot create a manual change"
            );
        }
        return apply(
                "LAB", sourceFactId, row, empty(), "DELETE",
                comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> appendLab(
            String visitId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        return append("LAB", visitId, payload, comment, rebuild, actorId, actorName);
    }

    public Map<String, Object> updateEvent(
            String eventId, JsonNode payload, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectEventById(eventId), "event"
        );
        return apply(
                "EVENT", eventId, row, payload, "UPSERT",
                comment, rebuild, actorId, actorName
        );
    }

    public Map<String, Object> deleteEvent(
            String eventId, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        Map<String, Object> row = requireRow(
                queryMapper.selectEventById(eventId), "event"
        );
        return apply(
                "EVENT", eventId, row, empty(), "DELETE",
                comment, rebuild, actorId, actorName
        );
    }

    /**
     * Patient edits are patient-scoped; rebuild one visit when visitId is
     * supplied, otherwise every visit of the patient.
     */
    public Map<String, Object> updatePatient(
            String patientId, String visitId, JsonNode payload, String comment,
            boolean rebuild, long actorId, String actorName
    ) {
        List<Map<String, Object>> rows = queryMapper.selectPatientSummary(patientId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "patient not found");
        }
        Map<String, Object> result = apply(
                "PATIENT", patientId, rows.get(0), payload, "UPSERT",
                comment, false, actorId, actorName
        );
        if (rebuild) {
            result.put(
                    "rebuilds",
                    rebuildPatient(patientId, visitId, comment, actorId, actorName)
            );
        } else {
            result.put("rebuilds", List.of());
        }
        return result;
    }

    private Map<String, Object> append(
            String entityType, String visitId, JsonNode payload, String comment,
            boolean rebuild, long actorId, String actorName
    ) {
        if (visitId == null || visitId.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "visit_id is required"
            );
        }
        String patientId = queryMapper.selectPatientIdForVisit(visitId);
        if (patientId == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "visit not found");
        }
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("patient_id", patientId);
        row.put("visit_id", visitId);
        return apply(
                entityType,
                "MANUAL-APPEND-" + UUID.randomUUID(),
                row,
                payload,
                "APPEND",
                comment,
                rebuild,
                actorId,
                actorName
        );
    }

    private Map<String, Object> apply(
            String entityType, String entityKey, Map<String, Object> row,
            JsonNode payload, String operation, String comment, boolean rebuild,
            long actorId, String actorName
    ) {
        JsonNode normalized = payload == null ? empty() : payload;
        if (!"DELETE".equals(operation)
                && (!normalized.isObject() || normalized.isEmpty())) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "payload must be a non-empty JSON object"
            );
        }
        String patientId = blankToNull(text(row, "patient_id"));
        String visitId = blankToNull(text(row, "visit_id"));

        Map<String, Object> active = changeMapper.selectActiveForEntity(
                entityType, entityKey
        );
        Map<String, Object> change;
        if (active != null && !"APPEND".equals(operation)) {
            JsonNode merged = merge(parseJson(active.get("payload_json")), normalized);
            long id = ((Number) active.get("id")).longValue();
            change = manualChangeService.update(
                    id,
                    new ManualChangePatchRequest(
                            entityKey, null, patientId, visitId, null,
                            operation, "BOTH", merged, null, comment
                    ),
                    actorId,
                    actorName
            );
        } else {
            change = manualChangeService.create(
                    new ManualChangeRequest(
                            entityType, entityKey, null, patientId, visitId,
                            null, operation, "BOTH", normalized, null, null,
                            comment
                    ),
                    actorId,
                    actorName
            );
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("change", change);
        if (rebuild && visitId != null) {
            result.put(
                    "rebuild",
                    rebuildService.rebuildVisit(visitId, actorId, actorName, null, comment)
            );
            Object changeId = change.get("id");
            if (changeId instanceof Number number) {
                result.put("change", manualChangeService.get(number.longValue()));
            }
        } else {
            result.put("rebuild", null);
            if (rebuild) {
                result.put(
                        "note",
                        "visit scope unknown; change will apply on the next "
                                + "extraction or rebuild"
                );
            }
        }
        return result;
    }

    private List<Map<String, Object>> rebuildPatient(
            String patientId, String visitId, String comment,
            long actorId, String actorName
    ) {
        List<Map<String, Object>> visits = visitId == null || visitId.isBlank()
                ? queryMapper.selectVisitsForPatient(patientId)
                : List.of(Map.of("visit_id", visitId));
        List<Map<String, Object>> results = new ArrayList<>();
        for (Map<String, Object> visit : visits) {
            String id = text(visit, "visit_id");
            if (id.isBlank()) {
                continue;
            }
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("visit_id", id);
            try {
                entry.put(
                        "job",
                        rebuildService.rebuildVisit(
                                id, actorId, actorName, null, comment
                        )
                );
            } catch (ResponseStatusException exception) {
                entry.put("status", exception.getStatusCode().value());
                entry.put("error", exception.getReason());
            }
            results.add(entry);
        }
        return results;
    }

    private Map<String, Object> requireRow(Map<String, Object> row, String label) {
        if (row == null) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, label + " not found"
            );
        }
        return row;
    }

    private JsonNode parseJson(Object value) {
        if (value == null) {
            return empty();
        }
        try {
            if (value instanceof byte[] bytes) {
                return objectMapper.readTree(bytes);
            }
            return objectMapper.readTree(String.valueOf(value));
        } catch (Exception exception) {
            return empty();
        }
    }

    private JsonNode merge(JsonNode base, JsonNode patch) {
        if (base == null || !base.isObject() || patch == null || !patch.isObject()) {
            return patch;
        }
        ObjectNode result = base.deepCopy();
        patch.fields().forEachRemaining(entry -> {
            JsonNode existing = result.get(entry.getKey());
            if (existing != null && existing.isObject()
                    && entry.getValue().isObject()) {
                result.set(entry.getKey(), merge(existing, entry.getValue()));
            } else {
                result.set(entry.getKey(), entry.getValue());
            }
        });
        return result;
    }

    private ObjectNode empty() {
        return objectMapper.createObjectNode();
    }

    private String text(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
