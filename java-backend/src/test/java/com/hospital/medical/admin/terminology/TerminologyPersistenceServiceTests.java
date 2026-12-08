package com.hospital.medical.admin.terminology;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingInsert;

@ExtendWith(MockitoExtension.class)
class TerminologyPersistenceServiceTests {

    @Mock
    private TerminologyPersistenceMapper mapper;

    private final ObjectMapper objectMapper = new ObjectMapper();
    private TerminologyPersistenceService service;

    @BeforeEach
    void setUp() {
        service = new TerminologyPersistenceService(mapper, objectMapper);
        when(mapper.countConcept("LC-1", "v1")).thenReturn(1);
        when(mapper.selectLatestMapping("P-1", "disease", "高血压", "v1"))
                .thenReturn(null);
        when(mapper.selectPendingReviews("P-1")).thenReturn(List.of());
        doAnswer(invocation -> {
            TerminologyMappingInsert row = invocation.getArgument(0);
            row.setMappingId(42L);
            return 1;
        }).when(mapper).insertMapping(any(TerminologyMappingInsert.class));
    }

    @Test
    void autoApprovedDoesNotCreateConfirmationReview() throws Exception {
        service.persist("P-1", terms("auto_approved"));

        verify(mapper).insertMapping(any(TerminologyMappingInsert.class));
        verify(mapper, never()).insertReview(anyLong(), anyString());
    }

    @Test
    void needsReviewStillCreatesPendingReview() throws Exception {
        service.persist("P-1", terms("needs_review"));

        verify(mapper).insertReview(42L, "pending");
        verify(mapper, never()).insertReview(anyLong(), eq("pending_confirmation"));
    }

    private JsonNode terms(String decision) throws Exception {
        return objectMapper.readTree("""
                [{
                  "raw_term": "高血压",
                  "normalized_term": "高血压",
                  "term_type": "disease",
                  "source_field": "diagnoses",
                  "decision": "%s",
                  "confidence": 0.97,
                  "terminology_version": "v1",
                  "selected_concept": {
                    "local_concept_id": "LC-1",
                    "preferred_name": "高血压",
                    "definition": ""
                  },
                  "candidates": [],
                  "applied_rules": [],
                  "icd11_selected": null,
                  "icd11_candidates": [],
                  "icd11_lookup": {}
                }]
                """.formatted(decision));
    }
}
