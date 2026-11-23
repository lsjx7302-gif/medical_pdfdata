package com.hospital.medical.admin.terminology;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.dto.TerminologyCatalog;
import com.hospital.medical.admin.terminology.dto.ConceptCodeRow;
import com.hospital.medical.admin.terminology.dto.ConceptRow;
import com.hospital.medical.admin.terminology.dto.DescriptionRow;
import com.hospital.medical.admin.terminology.dto.RuleRow;

class TerminologyCatalogServiceTests {

    private final PythonServiceClient pythonClient = mock(PythonServiceClient.class);
    private final TerminologyPersistenceMapper mapper =
            mock(TerminologyPersistenceMapper.class);
    private final AuditService auditService = mock(AuditService.class);
    private final PlatformTransactionManager transactionManager =
            mock(PlatformTransactionManager.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final TerminologyCatalogService service = new TerminologyCatalogService(
            pythonClient, mapper, auditService, objectMapper, transactionManager
    );

    @Test
    void importsVersionConceptsCodesDescriptionsAndRules() {
        when(pythonClient.terminologyCatalog()).thenReturn(catalog(1, "2026.07.1"));
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));

        Map<String, Object> summary = service.importCatalog(1L, "admin");

        assertEquals("2026.07.1", summary.get("version"));
        assertEquals(1, summary.get("concepts"));
        assertEquals(1, summary.get("concept_codes"));
        assertEquals(1, summary.get("descriptions"));
        assertEquals(1, summary.get("rules"));

        verify(mapper).upsertVersion(
                "2026.07.1", "{\"ICD-11-MMS\":\"2026-01\"}"
        );
        verify(mapper).deactivateConcepts("2026.07.1");
        verify(mapper).deleteConceptCodes("2026.07.1");
        verify(mapper).deleteDescriptions("2026.07.1");
        verify(mapper).deleteRules("2026.07.1");
        verify(mapper).upsertConcept(
                new ConceptRow("LC-1", "disease", "高血压", "定义", "2026.07.1")
        );
        verify(mapper).upsertConceptCode(new ConceptCodeRow(
                "LC-1", "2026.07.1", "ICD-10-CM", "I10", "2026",
                "equivalent", 1
        ));
        verify(mapper).upsertDescription(new DescriptionRow(
                "LC-1-D001", "LC-1", "2026.07.1", "高血压", "高血压"
        ));
        verify(mapper).upsertRule(
                new RuleRow("r1", "disease", "^x", "", "2026.07.1")
        );
        verify(auditService).record(
                eq(1L), eq("admin"), eq("TERMINOLOGY_CATALOG_IMPORT"),
                eq("TERMINOLOGY_CATALOG"), eq("2026.07.1"),
                isNull(), isNull(), isNull(), eq(summary)
        );
    }

    @Test
    void rejectsUnsupportedContractVersion() {
        when(pythonClient.terminologyCatalog()).thenReturn(catalog(2, "2026.07.1"));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.importCatalog(1L, "admin")
        );

        assertEquals(HttpStatus.BAD_GATEWAY, exception.getStatusCode());
        verifyNoInteractions(mapper);
    }

    @Test
    void rejectsEmptyConceptList() {
        when(pythonClient.terminologyCatalog()).thenReturn(new TerminologyCatalog(
                1, "2026.07.1", Map.of(), List.of(), List.of()
        ));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.importCatalog(1L, "admin")
        );

        assertEquals(HttpStatus.BAD_GATEWAY, exception.getStatusCode());
        verifyNoInteractions(mapper);
    }

    private TerminologyCatalog catalog(int contractVersion, String version) {
        return new TerminologyCatalog(
                contractVersion,
                version,
                Map.of("ICD-11-MMS", "2026-01"),
                List.of(new TerminologyCatalog.Concept(
                        "LC-1", "disease", "高血压", "定义",
                        List.of(new TerminologyCatalog.ConceptCode(
                                "ICD-10-CM", "I10", "2026", "equivalent", true
                        )),
                        List.of(new TerminologyCatalog.Description(
                                "LC-1-D001", "高血压", "高血压", "preferred",
                                "zh-CN", "local", "active"
                        ))
                )),
                List.of(new TerminologyCatalog.Rule(
                        "r1", "disease", "^x", ""
                ))
        );
    }
}
