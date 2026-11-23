package com.hospital.medical.admin.review;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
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
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class ReviewControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private ReviewTaskService taskService;

    @MockBean
    private ReviewSyncService syncService;

    @Test
    void listRequiresAuthentication() throws Exception {
        mockMvc.perform(get("/api/v1/reviews"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void viewerCanListTasks() throws Exception {
        when(taskService.list(null, null, null, null, 50, 0)).thenReturn(
                new PageResponse<>(1, 50, 0, List.of(Map.of("id", 1)))
        );
        mockMvc.perform(
                        get("/api/v1/reviews")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value(1));
    }

    @Test
    void viewerCanReadContext() throws Exception {
        when(taskService.context(1L)).thenReturn(Map.<String, Object>of(
                "task", Map.of("id", 1),
                "clinical_row", Map.of("bp_id", "BP-1")
        ));

        mockMvc.perform(
                        get("/api/v1/reviews/1/context")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.task.id").value(1))
                .andExpect(jsonPath("$.clinical_row.bp_id").value("BP-1"));
    }

    @Test
    void viewerCannotClaim() throws Exception {
        mockMvc.perform(
                        post("/api/v1/reviews/1/claim")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanClaim() throws Exception {
        when(taskService.claim(1L, 1L, "reviewer")).thenReturn(
                Map.of("id", 1, "status", "CLAIMED")
        );
        mockMvc.perform(
                        post("/api/v1/reviews/1/claim")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("CLAIMED"));
    }

    @Test
    void syncRequiresAdmin() throws Exception {
        when(syncService.syncAll()).thenReturn(
                new ReviewSyncService.SyncResult(2, 0, 2)
        );
        mockMvc.perform(
                        post("/api/v1/reviews/sync")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isForbidden());
        mockMvc.perform(
                        post("/api/v1/reviews/sync")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tasksSeen").value(2));
    }

    @Test
    void resolveWithCorrectionUsesCorrectionFlow() throws Exception {
        when(taskService.resolveWithCorrection(
                eq(1L), eq(1L), eq("reviewer"), eq("CORRECTED"), eq("fix"), any()
        )).thenReturn(Map.of("id", 1, "status", "RESOLVED"));

        mockMvc.perform(
                        post("/api/v1/reviews/1/resolve")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"resolution\":\"CORRECTED\",\"comment\":\"fix\","
                                        + "\"correction\":{\"operation\":\"UPSERT\","
                                        + "\"payload\":{\"systolic\":\"130\"}}}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("RESOLVED"));

        verify(taskService).resolveWithCorrection(
                eq(1L), eq(1L), eq("reviewer"), eq("CORRECTED"), eq("fix"), any()
        );
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
