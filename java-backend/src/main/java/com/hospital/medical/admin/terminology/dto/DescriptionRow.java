package com.hospital.medical.admin.terminology.dto;

/** Values for one terminology_description upsert. */
public record DescriptionRow(
        String descriptionId,
        String conceptId,
        String terminologyVersion,
        String termText,
        String normalizedTerm
) {
}
