package com.hospital.medical.admin.clinical;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import com.fasterxml.jackson.databind.JsonNode;
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class ClinicalCrudControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private ClinicalCrudService service;

    @Test
    void viewerCannotWriteClinicalData() throws Exception {
        mockMvc.perform(
                        patch("/api/v1/clinical/blood-pressures/BP-1")
                                .header("Authorization", token("VIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"systolic\":\"120\"}")
                )
                .andExpect(status().isForbidden());

        verifyNoInteractions(service);
    }

    @Test
    void reviewerUpdatesBloodPressure() throws Exception {
        when(service.updateBloodPressure(
                eq("BP-1"), any(JsonNode.class), eq("fix"), eq(true),
                eq(1L), eq("reviewer")
        )).thenReturn(Map.<String, Object>of(
                "rebuild", Map.of("status", "SUCCESS")
        ));

        mockMvc.perform(
                        patch("/api/v1/clinical/blood-pressures/BP-1")
                                .param("comment", "fix")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"systolic\":\"120\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.rebuild.status").value("SUCCESS"));
    }

    @Test
    void reviewerAppendsDiagnosis() throws Exception {
        when(service.appendDiagnosis(
                eq("V-1"), any(JsonNode.class), isNull(), eq(true),
                eq(1L), eq("reviewer")
        )).thenReturn(Map.<String, Object>of("change", Map.of("id", 1)));

        mockMvc.perform(
                        post("/api/v1/visits/V-1/diagnoses")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"normalized_diagnosis\":\"高血压\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.change.id").value(1));
    }

    @Test
    void reviewerDeletesEventWithoutRebuild() throws Exception {
        Map<String, Object> result = new java.util.LinkedHashMap<>();
        result.put("rebuild", null);
        when(service.deleteEvent(
                eq("E-1"), isNull(), eq(false), eq(1L), eq("reviewer")
        )).thenReturn(result);

        mockMvc.perform(
                        delete("/api/v1/clinical/events/E-1")
                                .param("rebuild", "false")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk());
    }

    @Test
    void reviewerUpdatesPatient() throws Exception {
        when(service.updatePatient(
                eq("P-1"), isNull(), any(JsonNode.class), isNull(), eq(true),
                eq(1L), eq("reviewer")
        )).thenReturn(Map.<String, Object>of("rebuilds", java.util.List.of()));

        mockMvc.perform(
                        patch("/api/v1/clinical/patients/P-1")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"gender\":\"女\"}")
                )
                .andExpect(status().isOk());
    }

    private String token(String role) {
        AppUser user = new AppUser(
                1L, "reviewer", "hash", "Reviewer", role, true
        );
        return "Bearer " + jwtService.issue(user);
    }
}
