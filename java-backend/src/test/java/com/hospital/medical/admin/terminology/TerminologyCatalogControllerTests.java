package com.hospital.medical.admin.terminology;

import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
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
class TerminologyCatalogControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private TerminologyCatalogService service;

    @Test
    void nonAdminCannotImportCatalog() throws Exception {
        mockMvc.perform(
                        post("/api/v1/terminology/catalog/import")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isForbidden());

        verifyNoInteractions(service);
    }

    @Test
    void adminImportsCatalog() throws Exception {
        when(service.importCatalog(1L, "admin")).thenReturn(
                Map.<String, Object>of("version", "2026.07.1", "concepts", 1)
        );

        mockMvc.perform(
                        post("/api/v1/terminology/catalog/import")
                                .header("Authorization", token("ADMIN"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.version").value("2026.07.1"))
                .andExpect(jsonPath("$.concepts").value(1));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "admin", "hash", "Admin", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
