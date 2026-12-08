package com.hospital.medical.admin.extraction;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.multipart.MultipartFile;

import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

@SpringBootTest
@AutoConfigureMockMvc
class ExtractionControllerTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockBean
    private ExtractionService extractionService;

    @Test
    void viewerCanReadExtractionHistory() throws Exception {
        when(extractionService.listJobs(
                50, 0, null, null, null, null
        )).thenReturn(new PageResponse<>(
                1, 50, 0, List.of(Map.of("id", "job-1", "status", "SUCCEEDED"))
        ));

        mockMvc.perform(
                        get("/api/v1/extractions")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].id").value("job-1"));
    }

    @Test
    void viewerCanReadExtractionDetail() throws Exception {
        when(extractionService.jobDetail("job-1")).thenReturn(
                Map.of("id", "job-1", "status", "SUCCEEDED",
                        "summary", Map.of("visit_id", "V-1"))
        );

        mockMvc.perform(
                        get("/api/v1/extractions/job-1")
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value("job-1"))
                .andExpect(jsonPath("$.summary.visit_id").value("V-1"));
    }

    @Test
    void viewerCannotUpload() throws Exception {
        mockMvc.perform(
                        multipart("/api/v1/extractions")
                                .file(pdf())
                                .header("Authorization", token("VIEWER"))
                )
                .andExpect(status().isForbidden());
    }

    @Test
    void reviewerCanUpload() throws Exception {
        when(extractionService.extract(
                any(MultipartFile.class), eq("fast"), isNull(), eq(1L), eq("reviewer")
        )).thenReturn(Map.of("status", "success", "visit_id", "V-1"));

        mockMvc.perform(
                        multipart("/api/v1/extractions")
                                .file(pdf())
                                .param("mode", "fast")
                                .header("Authorization", token("REVIEWER"))
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("success"))
                .andExpect(jsonPath("$.visit_id").value("V-1"));
    }

    private MockMultipartFile pdf() {
        return new MockMultipartFile(
                "file",
                "case.pdf",
                "application/pdf",
                "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
        );
    }

    private String token(String role) {
        AppUser user = new AppUser(1L, "reviewer", "hash", "Reviewer", role, true);
        return "Bearer " + jwtService.issue(user);
    }
}
