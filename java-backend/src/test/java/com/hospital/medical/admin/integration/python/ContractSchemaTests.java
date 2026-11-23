package com.hospital.medical.admin.integration.python;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.IOException;
import java.lang.reflect.RecordComponent;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.integration.python.dto.TerminologyCatalog;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlan;

/**
 * Verifies that every field a Java DTO reads still exists in the Python-owned
 * contract snapshot. Regenerate the snapshot with
 * {@code python-service/tools/export_internal_openapi.py} whenever the
 * internal API models change.
 */
class ContractSchemaTests {

    private static final Path SNAPSHOT =
            Path.of("..", "docs", "contracts", "internal-openapi.json");

    @Test
    void extractionDtoFieldsExistInPythonContract() throws IOException {
        assertFieldsCovered("InternalExtractionResponse", ExtractionPayload.class);
    }

    @Test
    void terminologyCatalogDtoFieldsExistInPythonContract() throws IOException {
        assertFieldsCovered("InternalCatalogResponse", TerminologyCatalog.class);
        assertFieldsCovered("CatalogConcept", TerminologyCatalog.Concept.class);
        assertFieldsCovered("CatalogConceptCode", TerminologyCatalog.ConceptCode.class);
        assertFieldsCovered("CatalogDescription", TerminologyCatalog.Description.class);
        assertFieldsCovered("CatalogRule", TerminologyCatalog.Rule.class);
    }

    @Test
    void decisionPlanDtoFieldsExistInPythonContract() throws IOException {
        assertFieldsCovered("InternalDecisionPlanResponse", TerminologyDecisionPlan.class);
        assertFieldsCovered("DecisionPlanDecision", TerminologyDecisionPlan.Decision.class);
        assertFieldsCovered("DecisionPlanLearned", TerminologyDecisionPlan.Learned.class);
    }

    private void assertFieldsCovered(String schemaName, Class<?> recordType)
            throws IOException {
        Set<String> pythonFields = properties(schemaName);
        Set<String> missing = new TreeSet<>();
        for (RecordComponent component : recordType.getRecordComponents()) {
            String field = toSnakeCase(component.getName());
            if (!pythonFields.contains(field)) {
                missing.add(field);
            }
        }
        if (!missing.isEmpty()) {
            fail(schemaName + " is missing Java DTO fields " + missing
                    + "; regenerate docs/contracts/internal-openapi.json");
        }
    }

    private Set<String> properties(String schemaName) throws IOException {
        JsonNode root = new ObjectMapper().readTree(Files.readString(snapshot()));
        JsonNode properties = root.path("components")
                .path("schemas")
                .path(schemaName)
                .path("properties");
        assertTrue(properties.isObject(), "missing schema " + schemaName + " in " + snapshot());
        Set<String> names = new TreeSet<>();
        properties.fieldNames().forEachRemaining(names::add);
        return names;
    }

    private Path snapshot() {
        if (Files.isRegularFile(SNAPSHOT)) {
            return SNAPSHOT;
        }
        return Path.of("docs", "contracts", "internal-openapi.json");
    }

    private static String toSnakeCase(String name) {
        return name.replaceAll("([a-z0-9])([A-Z])", "$1_$2")
                .toLowerCase(Locale.ROOT);
    }
}
