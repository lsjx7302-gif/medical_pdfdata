package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

/**
 * End-to-end direct CRUD against a populated database and a running Python
 * service: HTTP PATCH -> manual_change -> Python rebuild -> Java persistence.
 *
 * Run with:
 *   MEDICAL_CRUD_TEST=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_parity_test...
 *   MEDICAL_PYTHON_SERVICE_TOKEN=<same as MEDICAL_INTERNAL_SERVICE_TOKEN>
 *   mvn test -Dtest=ClinicalCrudIntegrationTests
 */
@SpringBootTest
@AutoConfigureMockMvc
@EnabledIfEnvironmentVariable(named = "MEDICAL_CRUD_TEST", matches = "true")
class ClinicalCrudIntegrationTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private JwtService jwtService;

    @Test
    void updatesBloodPressureThroughManualChangeAndRebuild() throws Exception {
        Map<String, Object> row = jdbcTemplate.queryForMap(
                "SELECT bp_id FROM blood_pressure ORDER BY bp_id LIMIT 1"
        );
        String bpId = String.valueOf(row.get("bp_id"));
        String original = jdbcTemplate.queryForObject(
                "SELECT systolic FROM blood_pressure WHERE bp_id = ?",
                String.class,
                bpId
        );
        String updated = "123".equals(original) ? "124" : "123";
        String token = "Bearer " + jwtService.issue(
                new AppUser(1L, "reviewer", "hash", "Reviewer", "REVIEWER", true)
        );

        mockMvc.perform(
                        patch("/api/v1/clinical/blood-pressures/" + bpId)
                                .param("comment", "crud integration")
                                .header("Authorization", token)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"systolic\":\"" + updated + "\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.rebuild.status").value("SUCCESS"))
                .andExpect(jsonPath("$.change.status").value("ACTIVE"));

        assertEquals(
                updated,
                jdbcTemplate.queryForObject(
                        "SELECT systolic FROM blood_pressure WHERE bp_id = ?",
                        String.class,
                        bpId
                )
        );

        Integer active = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM manual_change "
                        + "WHERE entity_type = 'BP' AND entity_key = ? AND status = 'ACTIVE'",
                Integer.class,
                bpId
        );
        assertEquals(1, active);

        jdbcTemplate.update(
                "DELETE FROM manual_change WHERE entity_type = 'BP' AND entity_key = ?",
                bpId
        );
    }
}
