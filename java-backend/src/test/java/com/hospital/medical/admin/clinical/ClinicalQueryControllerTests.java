package com.hospital.medical.admin.clinical;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.common.PageResponse;

@SpringBootTest
@AutoConfigureMockMvc
class ClinicalQueryControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private ClinicalQueryService queryService;

    @Test
    void patientsRequireAuthentication() throws Exception {
        mockMvc.perform(get("/api/v1/patients"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @WithMockUser(roles = "VIEWER")
    void listPatients() throws Exception {
        when(queryService.listPatients(50, 0, null)).thenReturn(
                new PageResponse<>(1, 50, 0, List.of(Map.of("patient_id", "P-1")))
        );
        mockMvc.perform(get("/api/v1/patients"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].patient_id").value("P-1"));
    }

    @Test
    @WithMockUser(roles = "VIEWER")
    void searchPatientsPassesKeyword() throws Exception {
        when(queryService.listPatients(20, 0, "张")).thenReturn(
                new PageResponse<>(1, 20, 0, List.of(Map.of("masked_name", "张*")))
        );
        mockMvc.perform(get("/api/v1/patients")
                        .param("q", "张")
                        .param("limit", "20"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].masked_name").value("张*"));
    }

    @Test
    @WithMockUser(roles = "VIEWER")
    void missingPatientReturns404() throws Exception {
        when(queryService.patientDetail("missing")).thenReturn(null);
        mockMvc.perform(get("/api/v1/patients/missing"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("not_found"))
                .andExpect(jsonPath("$.message").value("patient not found"));
    }

    @Test
    @WithMockUser(roles = "VIEWER")
    void missingVisitReturns404() throws Exception {
        when(queryService.visitExists("missing")).thenReturn(false);
        mockMvc.perform(get("/api/v1/visits/missing/events"))
                .andExpect(status().isNotFound());
    }

    @Test
    @WithMockUser(roles = "VIEWER")
    void visitDetail() throws Exception {
        when(queryService.visitDetail("V-1")).thenReturn(
                Map.of("visit_id", "V-1", "counts", Map.of("events", 2))
        );
        mockMvc.perform(get("/api/v1/visits/V-1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.visit_id").value("V-1"))
                .andExpect(jsonPath("$.counts.events").value(2));
    }
}
