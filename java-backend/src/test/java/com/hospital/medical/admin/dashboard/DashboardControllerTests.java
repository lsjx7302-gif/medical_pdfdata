package com.hospital.medical.admin.dashboard;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class DashboardControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private DashboardService service;

    @Test
    void summaryRequiresAuthentication() throws Exception {
        mockMvc.perform(get("/api/v1/dashboard/summary"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void viewerCanReadSummary() throws Exception {
        when(service.summary()).thenReturn(Map.<String, Object>of(
                "patients", 10,
                "open_review_tasks", 3
        ));

        mockMvc.perform(
                        get("/api/v1/dashboard/summary")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.patients").value(10))
                .andExpect(jsonPath("$.open_review_tasks").value(3));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "viewer", "hash", "Viewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
