package com.hospital.medical.admin.terminology;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlan;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlanRequest;

@ExtendWith(MockitoExtension.class)
class TerminologyReviewServiceTests {

    @Mock
    private TerminologyReviewMapper mapper;
    @Mock
    private PythonServiceClient pythonClient;
    @Mock
    private AuditService auditService;
    @Mock
    private PlatformTransactionManager transactionManager;

    private final ObjectMapper objectMapper = new ObjectMapper();
    private TerminologyReviewService service;

    @BeforeEach
    void setUp() {
        service = new TerminologyReviewService(
                mapper,
                objectMapper,
                pythonClient,
                auditService,
                transactionManager
        );
    }

    @Test
    void resolveAppliesPythonPlanAndLearnsTheTerm() {
        stubResolve("pending");

        Map<String, Object> result = service.resolve(
                12L, "corrected", "LC-DIS-000007", "ok", 1L, "reviewer"
        );

        assertEquals("human_corrected", result.get("mapping_decision"));

        ArgumentCaptor<TerminologyDecisionPlanRequest> request =
                ArgumentCaptor.forClass(TerminologyDecisionPlanRequest.class);
        verify(pythonClient).terminologyDecisionPlan(request.capture());
        assertTrue(request.getValue().conceptExists());
        assertEquals("2026.07.1", request.getValue().review().terminologyVersion());
        assertEquals("心力衰竭", request.getValue().review().normalizedTerm());

        verify(mapper).updateReviewResolution(
                12L, "corrected", "reviewer", "LC-DIS-000007", "2026.07.1", "ok"
        );
        verify(mapper).updateMappingDecision(
                34L, "LC-DIS-000007", "human_corrected"
        );
        verify(mapper).upsertLearned(any());
        verify(auditService).record(
                eq(1L), eq("reviewer"), eq("TERMINOLOGY_REVIEW_RESOLVE"),
                eq("TERMINOLOGY_REVIEW"), eq("12"), eq("P-1"), isNull(),
                any(), any()
        );
    }

    @Test
    void resolveAcceptsPendingConfirmation() {
        stubResolve("pending_confirmation");

        service.resolve(12L, "corrected", "LC-DIS-000007", "ok", 1L, "reviewer");

        ArgumentCaptor<TerminologyDecisionPlanRequest> request =
                ArgumentCaptor.forClass(TerminologyDecisionPlanRequest.class);
        verify(pythonClient).terminologyDecisionPlan(request.capture());
        assertEquals("pending_confirmation", request.getValue().review().status());
    }

    @Test
    void enqueueAutoApprovedCreatesOneConfirmationRow() {
        when(mapper.selectAutoApprovedToEnqueue()).thenReturn(List.of(Map.of(
                "mapping_id", 34L,
                "term_type", "disease",
                "term_text", "心力衰竭",
                "terminology_version", "2026.07.1"
        )));

        Map<String, Object> result = service.enqueueAutoApproved(1L, "admin");

        assertEquals(1, result.get("enqueued"));
        assertEquals(1, result.get("scanned"));
        verify(mapper).insertReview(34L, "pending_confirmation");
        verify(auditService).record(
                eq(1L), eq("admin"), eq("TERMINOLOGY_ENQUEUE_AUTO_APPROVED"),
                eq("TERMINOLOGY_REVIEW"), eq("auto_approved"),
                isNull(), isNull(), isNull(), any()
        );
    }

    @Test
    void searchConceptsNormalizesKeyword() {
        when(mapper.searchConcepts("%心%", 20))
                .thenReturn(List.of(Map.of("concept_id", "LC-DIS-000007")));

        List<Map<String, Object>> rows = service.searchConcepts(" 心 ", 20);

        assertNotNull(rows);
        assertEquals("LC-DIS-000007", rows.get(0).get("concept_id"));
    }

    private void stubResolve(String status) {
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));
        when(mapper.selectReviewById(12L)).thenReturn(reviewRow(status));
        when(mapper.countActiveConcept("LC-DIS-000007", "2026.07.1"))
                .thenReturn(1);
        when(mapper.updateReviewResolution(
                12L, "corrected", "reviewer", "LC-DIS-000007", "2026.07.1", "ok"
        )).thenReturn(1);
        when(mapper.updateMappingDecision(
                34L, "LC-DIS-000007", "human_corrected"
        )).thenReturn(1);
        when(mapper.upsertLearned(any())).thenReturn(1);
        when(pythonClient.terminologyDecisionPlan(any())).thenReturn(plan());
    }

    private Map<String, Object> reviewRow(String status) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("review_id", 12L);
        row.put("mapping_id", 34L);
        row.put("review_status", status);
        row.put("patient_id", "P-1");
        row.put("source_field", "diagnosis");
        row.put("raw_term", "慢性心力衰竭急性发作");
        row.put("normalized_term", "心力衰竭");
        row.put("term_type", "disease");
        row.put("current_concept_id", "LC-DIS-000007");
        row.put("confidence", 0.82);
        row.put("mapping_decision", "auto_approved");
        row.put("match_evidence", "{\"candidates\":[],\"icd11_selected\":{}}");
        row.put("terminology_version", "2026.07.1");
        row.put("created_at", null);
        return row;
    }

    private TerminologyDecisionPlan plan() {
        TerminologyDecisionPlan.Learned learned = new TerminologyDecisionPlan.Learned(
                "慢性心力衰竭急性发作",
                "心力衰竭",
                "心力衰竭",
                "disease",
                "LC-DIS-000007",
                "human_corrected",
                "2026.07.1",
                "reviewer",
                12L,
                34L,
                "ok"
        );
        TerminologyDecisionPlan.Decision decision = new TerminologyDecisionPlan.Decision(
                12L,
                34L,
                "corrected",
                "reviewer",
                "LC-DIS-000007",
                "2026.07.1",
                "ok",
                "LC-DIS-000007",
                "human_corrected",
                learned
        );
        return new TerminologyDecisionPlan(
                1, "success", decision, objectMapper.createArrayNode()
        );
    }
}
