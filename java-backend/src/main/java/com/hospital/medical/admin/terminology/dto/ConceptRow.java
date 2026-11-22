package com.hospital.medical.admin.terminology.dto;

/** Values for one terminology_concept upsert. */
public record ConceptRow(
        String conceptId,
        String termType,
        String preferredName,
        String definitionText,
        String terminologyVersion
) {
}
