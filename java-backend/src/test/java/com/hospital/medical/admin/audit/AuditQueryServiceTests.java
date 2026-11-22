package com.hospital.medical.admin.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.sql.Timestamp;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.common.PageResponse;

class AuditQueryServiceTests {

    private static final Timestamp CREATED_AT =
            Timestamp.valueOf("2026-11-22 15:09:02");

    private final AuditLogMapper mapper = mock(AuditLogMapper.class);
    private final AuditQueryService service =
            new AuditQueryService(mapper, new ObjectMapper());

    @Test
    void listParsesBeforeAndAfterJsonAndAppliesFilters() {
        when(mapper.count(1L, "REVIEW_RESOLVE", null, null, null, null))
                .thenReturn(1L);
        when(mapper.selectPage(
                1L, "REVIEW_RESOLVE", null, null, null, null, 50, 0
        )).thenReturn(List.of(new AuditLogRow(
                7L, 1L, "Admin", "REVIEW_RESOLVE", "REVIEW_TASK", "42",
                null, null, "req-1", "127.0.0.1",
                "{\"status\":\"OPEN\"}", "{\"status\":\"RESOLVED\"}",
                CREATED_AT
        )));

        PageResponse<Map<String, Object>> page = service.list(
                1L, "REVIEW_RESOLVE", null, null, null, null, 50, 0
        );

        assertEquals(1, page.total());
        Map<String, Object> item = page.items().get(0);
        assertEquals("Admin", item.get("actor_name"));
        assertEquals("req-1", item.get("request_id"));
        assertEquals(CREATED_AT, item.get("created_at"));
        assertFalse(item.containsKey("before_json"));
        assertFalse(item.containsKey("after_json"));
        assertInstanceOf(JsonNode.class, item.get("before"));
        assertEquals("OPEN", ((JsonNode) item.get("before")).path("status").asText());
        assertEquals(
                "RESOLVED", ((JsonNode) item.get("after")).path("status").asText()
        );
    }

    @Test
    void blankFiltersAreNormalisedToNull() {
        when(mapper.count(null, null, null, null, null, null)).thenReturn(0L);
        when(mapper.selectPage(null, null, null, null, null, null, 10, 0))
                .thenReturn(List.of());

        service.list(null, "  ", "", null, " ", null, 10, 0);

        verify(mapper).count(null, null, null, null, null, null);
        verify(mapper).selectPage(null, null, null, null, null, null, 10, 0);
    }

    @Test
    void invalidJsonFallsBackToTextNode() {
        when(mapper.count(null, null, null, null, null, null)).thenReturn(1L);
        when(mapper.selectPage(null, null, null, null, null, null, 10, 0))
                .thenReturn(List.of(new AuditLogRow(
                        1L, null, null, "ACTION", null, null, null, null,
                        null, null, "not-json", null, CREATED_AT
                )));

        Map<String, Object> item = service.list(
                null, null, null, null, null, null, 10, 0
        ).items().get(0);

        assertEquals("not-json", ((JsonNode) item.get("before")).asText());
        assertNull(item.get("after"));
    }
}
