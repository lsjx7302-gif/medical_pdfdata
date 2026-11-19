package com.hospital.medical.admin.terminology;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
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
class TerminologyReviewControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private TerminologyReviewService service;

    @Test
    void viewerCanListPendingReviews() throws Exception {
        when(service.list(null, 50, 0)).thenReturn(
                new PageResponse<>(1, 50, 0, List.of(Map.of("review_id", 12)))
        );

        mockMvc.perform(
                        get("/api/v1/terminology/reviews")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].review_id").value(12));
    }

    @Test
    void viewerCannotResolve() throws Exception {
        mockMvc.perform(
                        post("/api/v1/terminology/reviews/12/resolve")
                                .header("Authorization", token("VIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"status\":\"corrected\",\"conceptId\":\"LC-1\"}")
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanResolve() throws Exception {
        when(service.resolve(12L, "corrected", "LC-1", "ok", 1L, "reviewer"))
                .thenReturn(Map.of(
                        "review_id", 12,
                        "status", "corrected",
                        "mapping_decision", "human_corrected"
                ));

        mockMvc.perform(
                        post("/api/v1/terminology/reviews/12/resolve")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"status\":\"corrected\",\"conceptId\":\"LC-1\","
                                        + "\"comment\":\"ok\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("corrected"))
                .andExpect(jsonPath("$.mapping_decision").value("human_corrected"));
    }

    @Test
    void invalidStatusIsRejected() throws Exception {
        mockMvc.perform(
                        post("/api/v1/terminology/reviews/12/resolve")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"status\":\"skipped\"}")
                )
                .andExpect(status().isBadRequest());
    }

    @Test
    void viewerCannotEnqueueAutoApproved() throws Exception {
        mockMvc.perform(
                        post("/api/v1/terminology/reviews/enqueue-auto-approved")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void adminCanEnqueueAutoApproved() throws Exception {
        when(service.enqueueAutoApproved(eq(1L), any())).thenReturn(
                Map.of("enqueued", 62, "status", "pending_confirmation")
        );

        mockMvc.perform(
                        post("/api/v1/terminology/reviews/enqueue-auto-approved")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.enqueued").value(62));
    }

    @Test
    void viewerCanSearchConcepts() throws Exception {
        when(service.searchConcepts("心", 20)).thenReturn(
                List.of(Map.of("concept_id", "LC-DIS-000007", "preferred_name", "心力衰竭"))
        );

        mockMvc.perform(
                        get("/api/v1/terminology/concepts")
                                .param("keyword", "心")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].concept_id").value("LC-DIS-000007"));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
