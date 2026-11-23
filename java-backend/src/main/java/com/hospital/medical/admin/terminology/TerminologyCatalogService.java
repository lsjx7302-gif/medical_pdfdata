package com.hospital.medical.admin.terminology;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.dto.TerminologyCatalog;
import com.hospital.medical.admin.terminology.dto.ConceptCodeRow;
import com.hospital.medical.admin.terminology.dto.ConceptRow;
import com.hospital.medical.admin.terminology.dto.DescriptionRow;
import com.hospital.medical.admin.terminology.dto.RuleRow;

/**
 * Imports the Python-owned terminology catalog into the Java-owned tables.
 * Python returns the payload; Java is the only DB writer. The import is an
 * upsert per (concept_id, terminology_version) and never deletes old versions.
 */
@Service
public class TerminologyCatalogService {

    private static final int CONTRACT_VERSION = 1;

    private final PythonServiceClient pythonClient;
    private final TerminologyPersistenceMapper mapper;
    private final AuditService auditService;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate transactionTemplate;

    public TerminologyCatalogService(
            PythonServiceClient pythonClient,
            TerminologyPersistenceMapper mapper,
            AuditService auditService,
            ObjectMapper objectMapper,
            PlatformTransactionManager transactionManager
    ) {
        this.pythonClient = pythonClient;
        this.mapper = mapper;
        this.auditService = auditService;
        this.objectMapper = objectMapper;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    public Map<String, Object> importCatalog(long actorId, String actorName) {
        TerminologyCatalog catalog = pythonClient.terminologyCatalog();
        validate(catalog);
        String version = catalog.version().trim();
        String systemVersionsJson = toJson(catalog.systemVersions());
        int[] counts = new int[4];

        transactionTemplate.executeWithoutResult(status -> {
            mapper.upsertVersion(version, systemVersionsJson);
            // Snapshot semantics for this version: concepts not in the new
            // catalog become inactive; descriptions/codes/rules are replaced.
            mapper.deactivateConcepts(version);
            mapper.deleteConceptCodes(version);
            mapper.deleteDescriptions(version);
            mapper.deleteRules(version);
            for (TerminologyCatalog.Concept concept : nullSafe(catalog.concepts())) {
                if (concept == null || blank(concept.conceptId())) {
                    continue;
                }
                if (blank(concept.termType()) || blank(concept.preferredName())) {
                    throw new ResponseStatusException(
                            HttpStatus.BAD_GATEWAY,
                            "terminology concept " + concept.conceptId()
                                    + " is missing term_type or preferred_name"
                    );
                }
                mapper.upsertConcept(new ConceptRow(
                        concept.conceptId(),
                        concept.termType(),
                        concept.preferredName(),
                        nullToEmpty(concept.definitionText()),
                        version
                ));
                counts[0]++;
                for (TerminologyCatalog.ConceptCode code
                        : nullSafe(concept.conceptCodes())) {
                    if (code == null || blank(code.system()) || blank(code.code())) {
                        continue;
                    }
                    mapper.upsertConceptCode(new ConceptCodeRow(
                            concept.conceptId(),
                            version,
                            code.system(),
                            code.code(),
                            nullToEmpty(code.version()),
                            blank(code.equivalence())
                                    ? "related" : code.equivalence(),
                            Boolean.TRUE.equals(code.preferred()) ? 1 : 0
                    ));
                    counts[1]++;
                }
                for (TerminologyCatalog.Description description
                        : nullSafe(concept.descriptions())) {
                    if (description == null
                            || blank(description.descriptionId())
                            || blank(description.term())) {
                        continue;
                    }
                    mapper.upsertDescription(new DescriptionRow(
                            description.descriptionId(),
                            concept.conceptId(),
                            version,
                            description.term(),
                            nullToEmpty(description.normalizedTerm())
                    ));
                    counts[2]++;
                }
            }
            if (counts[0] == 0) {
                throw new ResponseStatusException(
                        HttpStatus.BAD_GATEWAY,
                        "terminology catalog has no valid concepts"
                );
            }
            for (TerminologyCatalog.Rule rule : nullSafe(catalog.rules())) {
                if (rule == null || blank(rule.ruleId())) {
                    continue;
                }
                mapper.upsertRule(new RuleRow(
                        rule.ruleId(),
                        rule.termType(),
                        nullToEmpty(rule.patternText()),
                        nullToEmpty(rule.replacementText()),
                        version
                ));
                counts[3]++;
            }
        });

        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("version", version);
        summary.put("concepts", counts[0]);
        summary.put("concept_codes", counts[1]);
        summary.put("descriptions", counts[2]);
        summary.put("rules", counts[3]);
        auditService.record(
                actorId, actorName, "TERMINOLOGY_CATALOG_IMPORT",
                "TERMINOLOGY_CATALOG", version, null, null, null, summary
        );
        return summary;
    }

    private void validate(TerminologyCatalog catalog) {
        if (catalog == null
                || catalog.contractVersion() == null
                || catalog.contractVersion() != CONTRACT_VERSION) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "unsupported terminology catalog contract"
            );
        }
        if (blank(catalog.version())
                || catalog.concepts() == null
                || catalog.concepts().isEmpty()) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY, "terminology catalog is empty"
            );
        }
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value == null ? Map.of() : value);
        } catch (JsonProcessingException exception) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "invalid system_versions in terminology catalog",
                    exception
            );
        }
    }

    private <T> List<T> nullSafe(List<T> values) {
        return values == null ? List.of() : values;
    }

    private boolean blank(String value) {
        return value == null || value.isBlank();
    }

    private String nullToEmpty(String value) {
        return value == null ? "" : value;
    }
}
