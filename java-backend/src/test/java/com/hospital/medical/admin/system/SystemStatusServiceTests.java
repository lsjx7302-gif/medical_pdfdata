package com.hospital.medical.admin.system;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.PythonServiceException;

class SystemStatusServiceTests {

    private final JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);
    private final PythonServiceClient pythonClient =
            mock(PythonServiceClient.class);
    private final SystemStatusService service = new SystemStatusService(
            jdbcTemplate, pythonClient, "0.1.0", 7, 3600
    );

    @Test
    void reportsOkWhenEveryComponentIsHealthy() {
        when(jdbcTemplate.queryForObject("SELECT 1", Integer.class))
                .thenReturn(1);
        when(jdbcTemplate.queryForObject("SELECT VERSION()", String.class))
                .thenReturn("8.4.0");
        when(pythonClient.health()).thenReturn(Map.of(
                "status", "ok", "version", "1.0.0"
        ));
        when(pythonClient.readiness()).thenReturn(Map.of(
                "status", "ok", "database", "ok", "icd_api", "ok", "error", ""
        ));
        when(pythonClient.internalHealth()).thenReturn(Map.of(
                "contract_version", 1, "stateless", true
        ));

        Map<String, Object> status = service.status();

        assertEquals("ok", status.get("status"));
        assertEquals("8.4.0", component(status, "database").get("version"));
        assertEquals("1.0.0", component(status, "python").get("version"));
        assertEquals("ok", component(status, "python").get("database"));
        assertEquals("ok", component(status, "icd11").get("status"));
    }

    @Test
    void reportsDegradedWhenIcdIsUnavailable() {
        when(jdbcTemplate.queryForObject("SELECT 1", Integer.class))
                .thenReturn(1);
        when(jdbcTemplate.queryForObject("SELECT VERSION()", String.class))
                .thenReturn("8.4.0");
        when(pythonClient.health()).thenReturn(Map.of(
                "status", "ok", "version", "1.0.0"
        ));
        when(pythonClient.readiness()).thenReturn(Map.of(
                "status", "degraded",
                "database", "ok",
                "icd_api", "unavailable",
                "error", "ICD down"
        ));
        when(pythonClient.internalHealth()).thenReturn(Map.of(
                "contract_version", 1, "stateless", true
        ));

        Map<String, Object> status = service.status();

        assertEquals("degraded", status.get("status"));
        assertEquals("degraded", component(status, "python").get("status"));
        assertEquals("unavailable",
                component(status, "icd11").get("status"));
    }

    @Test
    void reportsDegradedWhenPythonIsUnreachable() {
        when(jdbcTemplate.queryForObject("SELECT 1", Integer.class))
                .thenReturn(1);
        when(jdbcTemplate.queryForObject("SELECT VERSION()", String.class))
                .thenReturn("8.4.0");
        when(pythonClient.health()).thenThrow(
                new PythonServiceException(502, "connection refused")
        );

        Map<String, Object> status = service.status();

        assertEquals("degraded", status.get("status"));
        assertEquals("unreachable",
                component(status, "python").get("status"));
        assertEquals("unreachable",
                component(status, "icd11").get("status"));
    }

    @Test
    void reportsDownWhenDatabaseIsUnavailable() {
        when(jdbcTemplate.queryForObject(eq("SELECT 1"), eq(Integer.class)))
                .thenThrow(new RuntimeException("db down"));
        when(pythonClient.health()).thenThrow(
                new PythonServiceException(502, "connection refused")
        );

        Map<String, Object> status = service.status();

        assertEquals("down", status.get("status"));
        assertEquals("down", component(status, "database").get("status"));
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> component(
            Map<String, Object> status, String key
    ) {
        return (Map<String, Object>) status.get(key);
    }
}
