package com.hospital.medical.admin.extraction;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.ClinicalPersistenceService;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.PythonServiceException;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.manualchange.ManualChangeService;

@ExtendWith(MockitoExtension.class)
class ExtractionServiceTests {

    @Mock
    private PythonServiceClient pythonClient;
    @Mock
    private ClinicalPersistenceService clinicalPersistence;
    @Mock
    private ManualChangeService manualChangeService;
    @Mock
    private AuditService auditService;
    @Mock
    private ExtractionJobMapper jobMapper;
    @Mock
    private PlatformTransactionManager transactionManager;

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Test
    void rejectsEmptyUploadBeforeCallingPython() {
        ExtractionService service = service();
        MockMultipartFile file = new MockMultipartFile(
                "file", "case.pdf", "application/pdf", new byte[0]
        );

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.extract(file, null, null, 1L, "reviewer")
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        verifyNoInteractions(pythonClient);
        verifyNoInteractions(jobMapper);
    }

    @Test
    void rejectsNonPdfUpload() {
        ExtractionService service = service();
        MockMultipartFile file = new MockMultipartFile(
                "file", "case.txt", "text/plain", "not a pdf".getBytes(StandardCharsets.UTF_8)
        );

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.extract(file, null, null, 1L, "reviewer")
        );

        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, exception.getStatusCode());
        verifyNoInteractions(jobMapper);
    }

    @Test
    void persistsSuccessfulPayloadAndMarksAppliedChanges() {
        ExtractionService service = service();
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));
        when(manualChangeService.learnedTerms()).thenReturn(List.of());
        when(manualChangeService.activeChangesForFile("case.pdf"))
                .thenReturn(List.of(Map.of("id", 5L)));

        ExtractionPayload payload = payload();
        when(pythonClient.extract(
                any(), eq("case.pdf"), eq("application/pdf"), eq("fast"), eq(true),
                any(), any()
        )).thenReturn(payload);

        MockMultipartFile file = new MockMultipartFile(
                "file", "case.pdf", "application/pdf",
                "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
        );
        Map<String, Object> summary = service.extract(
                file, "fast", true, 1L, "reviewer"
        );

        assertEquals("V-1", summary.get("visit_id"));
        assertEquals("P-1", summary.get("patient_id"));
        assertEquals("", summary.get("pdf_path"));
        assertEquals(1, ((Number) summary.get("overlay_revision")).intValue());
        assertNotNull(summary.get("job_id"));
        verify(jobMapper).insertJob(
                anyString(), eq("case.pdf"), anyLong(), eq("application/pdf"),
                eq("fast"), eq(true), eq(1L), eq("reviewer")
        );
        verify(jobMapper).markSucceeded(
                anyString(), eq("P-1"), eq("V-1"), anyString()
        );
        ArgumentCaptor<ExtractionPayload> persisted =
                ArgumentCaptor.forClass(ExtractionPayload.class);
        verify(clinicalPersistence).persist(persisted.capture());
        assertEquals("", persisted.getValue().pdfPath());
        assertEquals(
                "",
                persisted.getValue().raw()
                        .path("source_documents").get(0).path("pdf_path").asText()
        );
        verify(manualChangeService).markApplied(List.of(5L));
        verify(manualChangeService).markOrphans(List.of());
        verify(auditService).record(
                eq(1L), eq("reviewer"), eq("EXTRACTION_SUCCESS"), eq("VISIT"),
                eq("V-1"), eq("P-1"), eq("V-1"), isNull(), any()
        );
    }

    @Test
    void blankModeDefaultsToAccurate() {
        ExtractionService service = service();
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));
        when(manualChangeService.learnedTerms()).thenReturn(List.of());
        when(manualChangeService.activeChangesForFile("case.pdf"))
                .thenReturn(List.of());
        when(pythonClient.extract(
                any(), eq("case.pdf"), eq("application/pdf"), eq("accurate"), isNull(),
                any(), any()
        )).thenReturn(payload());

        MockMultipartFile file = new MockMultipartFile(
                "file", "case.pdf", "application/pdf",
                "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
        );
        service.extract(file, " ", null, 1L, "reviewer");

        verify(jobMapper).insertJob(
                anyString(), eq("case.pdf"), anyLong(), eq("application/pdf"),
                eq("accurate"), isNull(), eq(1L), eq("reviewer")
        );
    }

    @Test
    void marksFailedWhenPythonRejectsTheUpload() {
        ExtractionService service = service();
        when(manualChangeService.learnedTerms()).thenReturn(List.of());
        when(manualChangeService.activeChangesForFile("case.pdf"))
                .thenReturn(List.of());
        when(pythonClient.extract(
                any(), eq("case.pdf"), eq("application/pdf"), eq("accurate"), isNull(),
                any(), any()
        )).thenThrow(new PythonServiceException(422, "bad pdf"));

        MockMultipartFile file = new MockMultipartFile(
                "file", "case.pdf", "application/pdf",
                "%PDF-1.4".getBytes(StandardCharsets.UTF_8)
        );
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.extract(file, null, null, 1L, "reviewer")
        );

        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, exception.getStatusCode());
        verify(jobMapper).markFailed(anyString(), eq("bad pdf"));
        verifyNoInteractions(clinicalPersistence);
    }

    private ExtractionService service() {
        return new ExtractionService(
                objectMapper,
                pythonClient,
                clinicalPersistence,
                manualChangeService,
                auditService,
                jobMapper,
                transactionManager
        );
    }

    private ExtractionPayload payload() {
        ObjectNode overlay = objectMapper.createObjectNode();
        overlay.putArray("applied_change_ids").add(5);
        overlay.putArray("orphan_change_ids");
        overlay.put("revision", 1);
        ObjectNode reportRows = objectMapper.createObjectNode();
        reportRows.putArray("blood_pressure");
        reportRows.putArray("diagnosis");
        reportRows.putArray("lab_result");
        reportRows.putArray("summary");
        ObjectNode raw = objectMapper.createObjectNode();
        raw.putArray("source_documents").addObject()
                .put("source_document_id", "SRC-1")
                .put("file_name", "case.pdf")
                .put("pdf_path", "/tmp/case.pdf");
        return new ExtractionPayload(
                1,
                "success",
                "case.pdf",
                "/tmp/case.pdf",
                2,
                objectMapper.createObjectNode(),
                "P-1",
                "V-1",
                raw,
                raw,
                "",
                reportRows,
                objectMapper.createObjectNode(),
                objectMapper.createArrayNode(),
                overlay,
                objectMapper.createArrayNode(),
                ""
        );
    }
}
