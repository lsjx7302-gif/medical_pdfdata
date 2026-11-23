package com.hospital.medical.admin.clinical;

import static org.hamcrest.Matchers.containsString;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.test.web.servlet.MockMvc;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class ArtifactControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @Autowired
    private ObjectMapper objectMapper;

    @MockBean
    private ArtifactService artifactService;

    @Test
    void viewerCannotDownloadArtifacts() throws Exception {
        mockMvc.perform(
                        get("/api/v1/visits/V-1/artifacts/json")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanDownloadJsonArtifact() throws Exception {
        when(artifactService.load("V-1", "json")).thenReturn(
                new ArtifactService.Artifact(
                        objectMapper.readTree("{\"raw\":{\"patient_internal_id\":\"P-1\"}}"),
                        "V-1-json.json"
                )
        );

        mockMvc.perform(
                        get("/api/v1/visits/V-1/artifacts/json")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(header().string(
                        "Content-Disposition", containsString("V-1-json.json")
                ))
                .andExpect(jsonPath("$.raw.patient_internal_id").value("P-1"));
    }

    @Test
    void reviewerCanDownloadCsvArtifact() throws Exception {
        when(artifactService.loadCsv("V-1")).thenReturn(
                new ArtifactService.CsvArtifact(
                        new byte[]{80, 75, 3, 4}, "V-1-csv.zip"
                )
        );

        mockMvc.perform(
                        get("/api/v1/visits/V-1/artifacts/csv")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(header().string(
                        "Content-Disposition", containsString("V-1-csv.zip")
                ))
                .andExpect(header().string(
                        "Content-Type", containsString("application/zip")
                ))
                .andExpect(content().bytes(new byte[]{80, 75, 3, 4}));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
