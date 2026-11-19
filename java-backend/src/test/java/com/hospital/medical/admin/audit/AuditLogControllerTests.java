package com.hospital.medical.admin.audit;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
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
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class AuditLogControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private AuditQueryService service;

    @Test
    void nonAdminCannotReadAuditLogs() throws Exception {
        mockMvc.perform(
                        get("/api/v1/audit-logs")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void adminCanReadAuditLogs() throws Exception {
        when(service.list(
                isNull(), eq("REVIEW_RESOLVE"), isNull(), isNull(), isNull(), isNull(),
                eq(50), eq(0)
        )).thenReturn(new PageResponse<>(1, 50, 0, List.of(Map.of("id", 7))));

        mockMvc.perform(
                        get("/api/v1/audit-logs")
                                .param("action", "REVIEW_RESOLVE")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value(7));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "admin", "hash", "Admin", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
