package com.hospital.medical.admin.clinical;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.web.servlet.MockMvc;

/**
 * Read-only API integration test against a populated (parity) database.
 * Run with MEDICAL_QUERY_TEST=true and SPRING_DATASOURCE_URL pointing at it.
 */
@SpringBootTest
@AutoConfigureMockMvc
@EnabledIfEnvironmentVariable(named = "MEDICAL_QUERY_TEST", matches = "true")
class ClinicalQueryIntegrationTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    @WithMockUser(roles = "VIEWER")
    void readsPatientsAndVisitDetails() throws Exception {
        String patientId = jdbcTemplate.queryForObject(
                "SELECT patient_id FROM patient_info ORDER BY patient_id LIMIT 1",
                String.class
        );
        String visitId = jdbcTemplate.queryForObject(
                "SELECT visit_id FROM visit ORDER BY visit_id LIMIT 1",
                String.class
        );

        mockMvc.perform(get("/api/v1/patients"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(10))
                .andExpect(jsonPath("$.items").isArray());

        mockMvc.perform(get("/api/v1/patients").param("q", patientId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].patient_id").value(patientId));

        mockMvc.perform(get("/api/v1/patients/{id}", patientId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.patient_id").value(patientId))
                .andExpect(jsonPath("$.visits").isArray())
                .andExpect(jsonPath("$.report_rows").exists());

        mockMvc.perform(get("/api/v1/visits/{id}", visitId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.visit_id").value(visitId))
                .andExpect(jsonPath("$.counts").exists());

        mockMvc.perform(get("/api/v1/visits/{id}/events", visitId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray());

        mockMvc.perform(get("/api/v1/visits/{id}/report-rows", visitId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.blood_pressure").isArray())
                .andExpect(jsonPath("$.diagnosis").isArray())
                .andExpect(jsonPath("$.lab_result").isArray());

        mockMvc.perform(get("/api/v1/visits/{id}/archive-status", visitId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.available").value(true));
    }
}
