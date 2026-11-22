package com.hospital.medical.admin.terminology.dto;

/** Values for one terminology_concept_code upsert. */
public record ConceptCodeRow(
        String conceptId,
        String terminologyVersion,
        String codeSystem,
        String codeValue,
        String codeVersion,
        String equivalence,
        int preferred
) {
}
