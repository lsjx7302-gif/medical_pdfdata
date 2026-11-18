package com.hospital.medical.admin.rebuild;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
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

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class RebuildControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private RebuildService rebuildService;

    @Test
    void viewerCannotRebuild() throws Exception {
        mockMvc.perform(
                        post("/api/v1/visits/V-1/rebuild")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanRebuild() throws Exception {
        when(rebuildService.rebuildVisit("V-1", 1L, "reviewer", 9L, "fix"))
                .thenReturn(Map.of("id", "job-1", "status", "SUCCESS"));

        mockMvc.perform(
                        post("/api/v1/visits/V-1/rebuild")
                                .header("Authorization", token("REVIEWER"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"reviewTaskId\":9,\"comment\":\"fix\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value("job-1"))
                .andExpect(jsonPath("$.status").value("SUCCESS"));
    }

    @Test
    void viewerCanReadJob() throws Exception {
        when(rebuildService.getJob("job-1")).thenReturn(
                Map.of("id", "job-1", "status", "SUCCESS")
        );

        mockMvc.perform(
                        get("/api/v1/rebuild-jobs/job-1")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("SUCCESS"));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
