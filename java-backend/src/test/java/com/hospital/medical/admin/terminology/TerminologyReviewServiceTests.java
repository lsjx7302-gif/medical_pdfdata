package com.hospital.medical.admin.terminology;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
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
import org.springframework.jdbc.core.JdbcTemplate;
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
    private JdbcTemplate jdbcTemplate;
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
                jdbcTemplate,
                objectMapper,
                pythonClient,
                auditService,
                transactionManager
        );
    }

    @Test
    void resolveAppliesPythonPlanAndLearnsTheTerm() {
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));
        when(jdbcTemplate.queryForList(
                contains("FROM terminology_review r"), any(Object[].class)
        )).thenReturn(List.of(reviewRow("pending")));
        when(jdbcTemplate.queryForObject(
                contains("FROM terminology_concept"), eq(Integer.class), any(), any()
        )).thenReturn(1);
        when(jdbcTemplate.update(anyString(), any(Object[].class))).thenReturn(1);
        when(pythonClient.terminologyDecisionPlan(any())).thenReturn(plan());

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

        verify(jdbcTemplate).update(
                contains("UPDATE terminology_review"), any(Object[].class)
        );
        verify(jdbcTemplate).update(
                contains("UPDATE terminology_mapping"), any(Object[].class)
        );
        verify(jdbcTemplate).update(
                contains("INSERT INTO terminology_learned"), any(Object[].class)
        );
        verify(auditService).record(
                eq(1L), eq("reviewer"), eq("TERMINOLOGY_REVIEW_RESOLVE"),
                eq("TERMINOLOGY_REVIEW"), eq("12"), eq("P-1"), eq(null), any(), any()
        );
    }

    @Test
    void resolveAcceptsPendingConfirmation() {
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));
        when(jdbcTemplate.queryForList(
                contains("FROM terminology_review r"), any(Object[].class)
        )).thenReturn(List.of(reviewRow("pending_confirmation")));
        when(jdbcTemplate.queryForObject(
                contains("FROM terminology_concept"), eq(Integer.class), any(), any()
        )).thenReturn(1);
        when(jdbcTemplate.update(anyString(), any(Object[].class))).thenReturn(1);
        when(pythonClient.terminologyDecisionPlan(any())).thenReturn(plan());

        service.resolve(12L, "corrected", "LC-DIS-000007", "ok", 1L, "reviewer");

        ArgumentCaptor<TerminologyDecisionPlanRequest> request =
                ArgumentCaptor.forClass(TerminologyDecisionPlanRequest.class);
        verify(pythonClient).terminologyDecisionPlan(request.capture());
        assertEquals("pending_confirmation", request.getValue().review().status());
    }

    @Test
    void enqueueAutoApprovedCreatesOneConfirmationRow() {
        when(jdbcTemplate.queryForList(anyString())).thenReturn(List.of(Map.of(
                "mapping_id", 34L,
                "term_type", "disease",
                "term_text", "心力衰竭",
                "terminology_version", "2026.07.1"
        )));

        Map<String, Object> result = service.enqueueAutoApproved(1L, "admin");

        assertEquals(1, result.get("enqueued"));
        assertEquals(1, result.get("scanned"));
        verify(jdbcTemplate).update(
                contains("INSERT INTO terminology_review"), any(Object[].class)
        );
        verify(auditService).record(
                eq(1L), eq("admin"), eq("TERMINOLOGY_ENQUEUE_AUTO_APPROVED"),
                eq("TERMINOLOGY_REVIEW"), eq("auto_approved"),
                eq(null), eq(null), eq(null), any()
        );
    }

    @Test
    void searchConceptsNormalizesKeyword() {
        when(jdbcTemplate.queryForList(
                anyString(), any(Object[].class)
        )).thenReturn(List.of(Map.of("concept_id", "LC-DIS-000007")));

        List<Map<String, Object>> rows = service.searchConcepts(" 心 ", 20);

        assertNotNull(rows);
        assertEquals("LC-DIS-000007", rows.get(0).get("concept_id"));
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
