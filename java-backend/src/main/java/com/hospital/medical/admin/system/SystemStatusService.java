package com.hospital.medical.admin.system;

import java.lang.management.ManagementFactory;
import java.lang.management.RuntimeMXBean;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.hospital.medical.admin.integration.python.PythonServiceClient;

/**
 * Aggregated health view for the ADMIN-only system status page.
 * Each component is checked independently so one failure does not hide the
 * status of the others.
 */
@Service
public class SystemStatusService {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");

    private final JdbcTemplate jdbcTemplate;
    private final PythonServiceClient pythonClient;
    private final String appVersion;
    private final int archiveRetentionDays;
    private final long jwtTtlSeconds;

    public SystemStatusService(
            JdbcTemplate jdbcTemplate,
            PythonServiceClient pythonClient,
            @Value("${medical.admin.version:0.1.0}") String appVersion,
            @Value("${medical.admin.archive-retention-days:7}")
            int archiveRetentionDays,
            @Value("${medical.admin.jwt.ttl-seconds:3600}")
            long jwtTtlSeconds
    ) {
        this.jdbcTemplate = jdbcTemplate;
        this.pythonClient = pythonClient;
        this.appVersion = appVersion;
        this.archiveRetentionDays = archiveRetentionDays;
        this.jwtTtlSeconds = jwtTtlSeconds;
    }

    public Map<String, Object> status() {
        Map<String, Object> javaStatus = javaStatus();
        Map<String, Object> databaseStatus = databaseStatus();
        Map<String, Object> pythonStatus = pythonStatus();
        Map<String, Object> icdStatus = icdStatus(pythonStatus);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put(
                "checked_at",
                ZonedDateTime.now(ZONE)
                        .format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)
        );
        result.put("status", overall(databaseStatus, pythonStatus, icdStatus));
        result.put("java", javaStatus);
        result.put("database", databaseStatus);
        result.put("python", pythonStatus);
        result.put("icd11", icdStatus);
        result.put("config", Map.of(
                "app_version", appVersion,
                "archive_retention_days", archiveRetentionDays,
                "jwt_ttl_seconds", jwtTtlSeconds
        ));
        return result;
    }

    private Map<String, Object> javaStatus() {
        RuntimeMXBean runtime = ManagementFactory.getRuntimeMXBean();
        Map<String, Object> status = new LinkedHashMap<>();
        status.put("status", "ok");
        status.put("version", appVersion);
        status.put("uptime_seconds", Math.max(0, runtime.getUptime() / 1000));
        status.put(
                "time",
                ZonedDateTime.now(ZONE)
                        .format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)
        );
        status.put("timezone", ZONE.getId());
        return status;
    }

    private Map<String, Object> databaseStatus() {
        long started = System.nanoTime();
        Map<String, Object> status = new LinkedHashMap<>();
        try {
            jdbcTemplate.queryForObject("SELECT 1", Integer.class);
            String version = jdbcTemplate.queryForObject(
                    "SELECT VERSION()", String.class
            );
            status.put("status", "ok");
            status.put("version", version);
            status.put(
                    "latency_ms",
                    Math.max(0, (System.nanoTime() - started) / 1_000_000)
            );
        } catch (RuntimeException exception) {
            status.put("status", "down");
            status.put("error", message(exception));
        }
        return status;
    }

    private Map<String, Object> pythonStatus() {
        Map<String, Object> status = new LinkedHashMap<>();
        try {
            Map<String, Object> health = pythonClient.health();
            Map<String, Object> readiness = pythonClient.readiness();
            Map<String, Object> internal = pythonClient.internalHealth();

            String healthStatus = text(health.get("status"), "unknown");
            String readinessStatus =
                    text(readiness.get("status"), "unknown");
            String database = text(readiness.get("database"), "unknown");
            String icd = text(readiness.get("icd_api"), "unknown");
            boolean healthy = "ok".equals(healthStatus)
                    && "ok".equals(readinessStatus)
                    && "ok".equals(database)
                    && "ok".equals(icd);

            status.put("status", healthy ? "ok" : "degraded");
            status.put("version", health.get("version"));
            status.put(
                    "contract_version", internal.get("contract_version")
            );
            status.put("stateless", internal.get("stateless"));
            status.put("database", database);
            status.put("icd_api", icd);
            String error = text(
                    readiness.get("error"), text(health.get("error"), "")
            );
            if (!error.isBlank()) {
                status.put("error", error);
            }
        } catch (RuntimeException exception) {
            status.put("status", "unreachable");
            status.put("database", "unknown");
            status.put("icd_api", "unknown");
            status.put("error", message(exception));
        }
        return status;
    }

    private Map<String, Object> icdStatus(
            Map<String, Object> pythonStatus
    ) {
        String python = text(pythonStatus.get("status"), "unknown");
        String status = "unreachable".equals(python)
                ? "unreachable"
                : text(pythonStatus.get("icd_api"), "unknown");
        Map<String, Object> icd = new LinkedHashMap<>();
        icd.put("status", status);
        icd.put("checked_via", "python_readiness");
        Object error = pythonStatus.get("error");
        if (error != null && !"ok".equals(status)) {
            icd.put("error", error);
        }
        return icd;
    }

    private String overall(
            Map<String, Object> database,
            Map<String, Object> python,
            Map<String, Object> icd
    ) {
        if (!"ok".equals(database.get("status"))) {
            return "down";
        }
        if (!"ok".equals(python.get("status"))
                || !"ok".equals(icd.get("status"))) {
            return "degraded";
        }
        return "ok";
    }

    private String text(Object value, String fallback) {
        if (value == null) {
            return fallback;
        }
        String result = String.valueOf(value).trim();
        return result.isEmpty() ? fallback : result;
    }

    private String message(Throwable error) {
        String message = error.getMessage();
        return message == null || message.isBlank()
                ? error.getClass().getSimpleName()
                : message;
    }
}
