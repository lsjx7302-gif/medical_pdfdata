package com.hospital.medical.admin.clinical;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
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
class SourcePreviewControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private SourcePreviewService previewService;

    @Test
    void reviewerCanReadSourceText() throws Exception {
        when(previewService.sourceText("V-1")).thenReturn(Map.of(
                "visit_id", "V-1",
                "available", true,
                "raw_text", "患者原文",
                "retention_days", 7
        ));

        mockMvc.perform(
                        get("/api/v1/visits/V-1/source-text")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.available").value(true))
                .andExpect(jsonPath("$.raw_text").value("患者原文"));
    }

    @Test
    void viewerCannotReadSourceText() throws Exception {
        mockMvc.perform(
                        get("/api/v1/visits/V-1/source-text")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanReadSourcePdfInline() throws Exception {
        when(previewService.sourcePdf("V-1")).thenReturn(
                new SourcePreviewService.SourcePdf(
                        "case.pdf",
                        "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
                )
        );

        mockMvc.perform(
                        get("/api/v1/visits/V-1/source-pdf")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(content().contentType(MediaType.APPLICATION_PDF))
                .andExpect(content().bytes(
                        "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
                ));
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
