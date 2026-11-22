package com.hospital.medical.admin.audit;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.stereotype.Service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.common.PageResponse;

/** Read-only audit trail query. */
@Service
public class AuditQueryService {

    private final AuditLogMapper mapper;
    private final ObjectMapper objectMapper;

    public AuditQueryService(AuditLogMapper mapper, ObjectMapper objectMapper) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
    }

    public PageResponse<Map<String, Object>> list(
            Long actorId,
            String action,
            String entityType,
            String entityKey,
            String patientId,
            String visitId,
            int limit,
            int offset
    ) {
        String actionFilter = blankToNull(action);
        String entityTypeFilter = blankToNull(entityType);
        String entityKeyFilter = blankToNull(entityKey);
        String patientIdFilter = blankToNull(patientId);
        String visitIdFilter = blankToNull(visitId);

        long total = mapper.count(
                actorId, actionFilter, entityTypeFilter, entityKeyFilter,
                patientIdFilter, visitIdFilter
        );
        List<Map<String, Object>> items = mapper.selectPage(
                actorId, actionFilter, entityTypeFilter, entityKeyFilter,
                patientIdFilter, visitIdFilter, limit, offset
        ).stream().map(this::view).toList();
        return new PageResponse<>(total, limit, offset, items);
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    private Map<String, Object> view(AuditLogRow row) {
        Map<String, Object> view = new LinkedHashMap<>();
        view.put("id", row.id());
        view.put("actor_id", row.actorId());
        view.put("actor_name", row.actorName());
        view.put("action", row.action());
        view.put("entity_type", row.entityType());
        view.put("entity_key", row.entityKey());
        view.put("patient_id", row.patientId());
        view.put("visit_id", row.visitId());
        view.put("request_id", row.requestId());
        view.put("ip", row.ip());
        view.put("created_at", row.createdAt());
        view.put("before", parseJson(row.beforeJson()));
        view.put("after", parseJson(row.afterJson()));
        return view;
    }

    private JsonNode parseJson(String value) {
        if (value == null) {
            return null;
        }
        try {
            return objectMapper.readTree(value);
        } catch (Exception exception) {
            return objectMapper.getNodeFactory().textNode(value);
        }
    }
}
