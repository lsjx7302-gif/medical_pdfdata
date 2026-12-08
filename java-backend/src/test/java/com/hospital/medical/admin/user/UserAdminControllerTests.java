package com.hospital.medical.admin.user;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.dto.CreateUserRequest;
import com.hospital.medical.admin.user.dto.UpdateUserRequest;
import com.hospital.medical.admin.user.dto.UserSummaryDto;

@SpringBootTest
@AutoConfigureMockMvc
class UserAdminControllerTests {

    private static final UserSummaryDto VIEWER = new UserSummaryDto(
            2L, "alice", "Alice", "VIEWER", true, null, null
    );

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private UserAdminService service;

    @Test
    void nonAdminCannotListUsers() throws Exception {
        mockMvc.perform(
                        get("/api/v1/users")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void adminCanListUsers() throws Exception {
        when(service.list()).thenReturn(List.of(VIEWER));

        mockMvc.perform(
                        get("/api/v1/users")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].username").value("alice"))
                .andExpect(jsonPath("$[0].role").value("VIEWER"));
    }

    @Test
    void adminCreatesUser() throws Exception {
        when(service.create(any(CreateUserRequest.class), eq(1L), eq("admin")))
                .thenReturn(VIEWER);

        mockMvc.perform(
                        post("/api/v1/users")
                                .header("Authorization", token("ADMIN"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"username\":\"alice\","
                                        + "\"password\":\"secret123\","
                                        + "\"displayName\":\"Alice\","
                                        + "\"role\":\"VIEWER\"}")
                )
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.username").value("alice"))
                .andExpect(jsonPath("$.role").value("VIEWER"));
    }

    @Test
    void adminUpdatesUser() throws Exception {
        when(service.update(
                eq(2L), any(UpdateUserRequest.class), eq(1L), eq("admin")
        )).thenReturn(VIEWER);

        mockMvc.perform(
                        patch("/api/v1/users/2")
                                .header("Authorization", token("ADMIN"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"role\":\"VIEWER\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.username").value("alice"));
    }

    @Test
    void adminCreateRejectsInvalidRole() throws Exception {
        mockMvc.perform(
                        post("/api/v1/users")
                                .header("Authorization", token("ADMIN"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"username\":\"alice\","
                                        + "\"password\":\"secret123\","
                                        + "\"role\":\"OWNER\"}")
                )
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("validation_failed"))
                .andExpect(jsonPath("$.details.role").isNotEmpty());
    }

    @Test
    void adminResetsPassword() throws Exception {
        mockMvc.perform(
                        post("/api/v1/users/2/reset-password")
                                .header("Authorization", token("ADMIN"))
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"newPassword\":\"newsecret\"}")
                )
                .andExpect(status().isNoContent());

        verify(service).resetPassword(eq(2L), any(), eq(1L), eq("admin"));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "admin", "hash", "Admin", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
