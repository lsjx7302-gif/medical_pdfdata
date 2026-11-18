package com.hospital.medical.admin.migration;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.HashSet;
import java.util.Set;

import javax.sql.DataSource;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;

/**
 * Integration test for Flyway against a temporary MySQL database.
 *
 * Run with:
 *   MEDICAL_FLYWAY_TEST=true
 *   SPRING_FLYWAY_ENABLED=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_flyway_test...
 *   mvn test -Dtest=FlywayMigrationTests
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_FLYWAY_TEST", matches = "true")
class FlywayMigrationTests {

    private static final Set<String> EXPECTED_TABLES = Set.of(
            "app_user", "app_refresh_token", "manual_change", "review_task",
            "review_action", "audit_log", "patient_identity_link", "rebuild_job"
    );

    @Autowired
    private DataSource dataSource;

    @Test
    void managementTablesExist() throws Exception {
        Set<String> actual = new HashSet<>();
        try (Connection connection = dataSource.getConnection();
             Statement statement = connection.createStatement();
             ResultSet resultSet = statement.executeQuery(
                     "SELECT table_name FROM information_schema.tables "
                             + "WHERE table_schema = DATABASE()")) {
            while (resultSet.next()) {
                actual.add(resultSet.getString(1));
            }
        }

        Set<String> missing = new HashSet<>(EXPECTED_TABLES);
        missing.removeAll(actual);
        assertTrue(missing.isEmpty(), "missing Flyway tables: " + missing);
    }
}
