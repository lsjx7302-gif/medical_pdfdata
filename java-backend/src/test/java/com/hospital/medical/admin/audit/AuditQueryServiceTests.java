package com.hospital.medical.admin.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.common.PageResponse;

class AuditQueryServiceTests {

    private final JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);
    private final AuditQueryService service =
            new AuditQueryService(jdbcTemplate, new ObjectMapper());

    @Test
    void listParsesBeforeAndAfterJsonAndAppliesFilters() {
        when(jdbcTemplate.queryForObject(
                contains("COUNT(*) FROM audit_log"), eq(Long.class), any(Object[].class)
        )).thenReturn(1L);

        Map<String, Object> row = new LinkedHashMap<>();
        row.put("id", 7L);
        row.put("actor_id", 1L);
        row.put("action", "REVIEW_RESOLVE");
        row.put("before_json", "{\"status\":\"OPEN\"}");
        row.put("after_json", "{\"status\":\"RESOLVED\"}");
        when(jdbcTemplate.queryForList(
                anyString(), any(Object[].class)
        )).thenReturn(List.of(row));

        PageResponse<Map<String, Object>> page = service.list(
                1L, "REVIEW_RESOLVE", null, null, null, null, 50, 0
        );

        assertEquals(1, page.total());
        Map<String, Object> item = page.items().get(0);
        assertInstanceOf(JsonNode.class, item.get("before"));
        assertEquals("OPEN", ((JsonNode) item.get("before")).path("status").asText());
        assertEquals(
                "RESOLVED", ((JsonNode) item.get("after")).path("status").asText()
        );
    }
}
