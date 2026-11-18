package com.hospital.medical.admin.manualchange;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class ManualChangeControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private ManualChangeService service;

    @Test
    void viewerCanList() throws Exception {
        when(service.list(null, null, null, null, 50, 0)).thenReturn(
                new PageResponse<>(1, 50, 0, List.of(Map.of("id", 7)))
        );

        mockMvc.perform(
                        get("/api/v1/manual-changes")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value(7));
    }

    @Test
    void viewerCannotCreate() throws Exception {
        mockMvc.perform(
                        post("/api/v1/manual-changes")
                                .header("Authorization", token("VIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(validBody())
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanCreate() throws Exception {
        when(service.create(any(ManualChangeRequest.class), eq(1L), eq("reviewer")))
                .thenReturn(Map.of("id", 7, "status", "ACTIVE"));

        mockMvc.perform(
                        post("/api/v1/manual-changes")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(validBody())
                )
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value(7))
                .andExpect(jsonPath("$.status").value("ACTIVE"));
    }

    @Test
    void invalidBodyIsRejected() throws Exception {
        mockMvc.perform(
                        post("/api/v1/manual-changes")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"entityType\":\"BP\",\"entityKey\":\"BP-1\"}")
                )
                .andExpect(status().isBadRequest());
    }

    @Test
    void reviewerCanRetire() throws Exception {
        when(service.retire(7L, 1L, "reviewer")).thenReturn(
                Map.of("id", 7, "status", "RETIRED")
        );

        mockMvc.perform(
                        post("/api/v1/manual-changes/7/retire")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("RETIRED"));
    }

    @Test
    void reviewerCanPatch() throws Exception {
        when(service.update(eq(7L), any(), eq(1L), eq("reviewer"))).thenReturn(
                Map.of("id", 7, "revision", 2)
        );

        mockMvc.perform(
                        patch("/api/v1/manual-changes/7")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"commentText\":\"updated\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(2));
    }

    private String validBody() {
        return "{\"entityType\":\"BP\",\"entityKey\":\"BP-1\",\"patientId\":\"P-1\","
                + "\"visitId\":\"V-1\",\"operation\":\"UPSERT\",\"targetLayer\":\"BOTH\","
                + "\"payload\":{\"systolic\":\"120\",\"diastolic\":\"80\"}}";
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
