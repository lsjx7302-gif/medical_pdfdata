package com.hospital.medical.admin.user;

import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.LocalDateTime;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import com.hospital.medical.admin.user.dto.RefreshTokenRow;
import com.jayway.jsonpath.JsonPath;

@SpringBootTest
@AutoConfigureMockMvc
class AuthSecurityTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private PasswordEncoder passwordEncoder;

    @MockBean
    private UserMapper users;

    @MockBean
    private RefreshTokenMapper refreshTokens;

    @Test
    void healthEndpointIsPublic() throws Exception {
        mockMvc.perform(get("/api/v1/health"))
                .andExpect(status().isOk());
    }

    @Test
    void meRequiresAuthentication() throws Exception {
        mockMvc.perform(get("/api/v1/auth/me"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void loginReturnsTokenAndMeReturnsCurrentUser() throws Exception {
        AppUser user = new AppUser(
                1L,
                "admin",
                passwordEncoder.encode("secret"),
                "管理员",
                "ADMIN",
                true
        );
        when(users.selectByUsername("admin")).thenReturn(user);
        when(users.selectById(1L)).thenReturn(user);

        MvcResult loginResult = mockMvc.perform(
                        post("/api/v1/auth/login")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"username\":\"admin\",\"password\":\"secret\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.accessToken").isNotEmpty())
                .andExpect(jsonPath("$.user.role").value("ADMIN"))
                .andReturn();

        String token = JsonPath.read(
                loginResult.getResponse().getContentAsString(), "$.accessToken"
        );

        mockMvc.perform(
                        get("/api/v1/auth/me")
                                .header("Authorization", "Bearer " + token)
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.username").value("admin"))
                .andExpect(jsonPath("$.role").value("ADMIN"));
    }

    @Test
    void loginRejectsUnknownUserWithStableErrorCode() throws Exception {
        mockMvc.perform(
                        post("/api/v1/auth/login")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"username\":\"missing\",\"password\":\"wrong\"}")
                )
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("invalid_credentials"));
    }

    @Test
    void refreshReturnsANewTokenPairWithoutAccessToken() throws Exception {
        AppUser user = new AppUser(
                1L, "admin", "hash", "管理员", "ADMIN", true
        );
        when(users.selectById(1L)).thenReturn(user);
        when(refreshTokens.selectByHash(anyString())).thenReturn(
                new RefreshTokenRow(
                        9L, 1L, LocalDateTime.now().plusSeconds(60), false
                )
        );
        when(refreshTokens.revokeActive(anyString())).thenReturn(1);

        mockMvc.perform(
                        post("/api/v1/auth/refresh")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"refreshToken\":\"refresh-1\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.accessToken").isNotEmpty())
                .andExpect(jsonPath("$.refreshToken").isNotEmpty());
    }

    @Test
    void refreshRejectsUnknownToken() throws Exception {
        when(refreshTokens.selectByHash(anyString())).thenReturn(null);

        mockMvc.perform(
                        post("/api/v1/auth/refresh")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"refreshToken\":\"unknown\"}")
                )
                .andExpect(status().isUnauthorized());
    }

    @Test
    void logoutIsPublicAndRevokesTheToken() throws Exception {
        mockMvc.perform(
                        post("/api/v1/auth/logout")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"refreshToken\":\"refresh-1\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("revoked"));

        verify(refreshTokens).revoke(anyString());
    }
}
