package com.hospital.medical.admin.system;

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
class SystemStatusControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private SystemStatusService statusService;

    @Test
    void adminCanReadSystemStatus() throws Exception {
        when(statusService.status()).thenReturn(Map.of(
                "status", "ok",
                "java", Map.of("status", "ok"),
                "database", Map.of("status", "ok")
        ));

        mockMvc.perform(
                        get("/api/v1/system/status")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"))
                .andExpect(jsonPath("$.java.status").value("ok"));
    }

    @Test
    void viewerCannotReadSystemStatus() throws Exception {
        mockMvc.perform(
                        get("/api/v1/system/status")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void unauthenticatedRequestIsRejected() throws Exception {
        mockMvc.perform(get("/api/v1/system/status"))
                .andExpect(status().isUnauthorized());
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "admin", "hash", "Admin", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
