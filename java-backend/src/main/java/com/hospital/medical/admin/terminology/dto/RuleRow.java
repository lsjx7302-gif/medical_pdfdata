package com.hospital.medical.admin.terminology.dto;

/** Values for one terminology_rule upsert. */
public record RuleRow(
        String ruleId,
        String termType,
        String patternText,
        String replacementText,
        String terminologyVersion
) {
}
