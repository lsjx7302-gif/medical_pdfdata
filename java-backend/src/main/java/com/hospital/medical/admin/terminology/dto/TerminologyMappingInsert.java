package com.hospital.medical.admin.terminology.dto;

import java.math.BigDecimal;

/**
 * Mutable insert parameter: MyBatis writes the generated mapping_id back into
 * {@link #mappingId}, which a record cannot accept.
 */
public class TerminologyMappingInsert {

    private Long mappingId;
    private String patientId;
    private String sourceField;
    private String rawTerm;
    private String normalizedTerm;
    private String termType;
    private String conceptId;
    private BigDecimal confidence;
    private String decision;
    private String matchEvidence;
    private String terminologyVersion;
    private String icd11Code;
    private String icd11Title;
    private String icd11Uri;
    private String icd11ReleaseId;

    public Long getMappingId() {
        return mappingId;
    }

    public void setMappingId(Long mappingId) {
        this.mappingId = mappingId;
    }

    public String getPatientId() {
        return patientId;
    }

    public void setPatientId(String patientId) {
        this.patientId = patientId;
    }

    public String getSourceField() {
        return sourceField;
    }

    public void setSourceField(String sourceField) {
        this.sourceField = sourceField;
    }

    public String getRawTerm() {
        return rawTerm;
    }

    public void setRawTerm(String rawTerm) {
        this.rawTerm = rawTerm;
    }

    public String getNormalizedTerm() {
        return normalizedTerm;
    }

    public void setNormalizedTerm(String normalizedTerm) {
        this.normalizedTerm = normalizedTerm;
    }

    public String getTermType() {
        return termType;
    }

    public void setTermType(String termType) {
        this.termType = termType;
    }

    public String getConceptId() {
        return conceptId;
    }

    public void setConceptId(String conceptId) {
        this.conceptId = conceptId;
    }

    public BigDecimal getConfidence() {
        return confidence;
    }

    public void setConfidence(BigDecimal confidence) {
        this.confidence = confidence;
    }

    public String getDecision() {
        return decision;
    }

    public void setDecision(String decision) {
        this.decision = decision;
    }

    public String getMatchEvidence() {
        return matchEvidence;
    }

    public void setMatchEvidence(String matchEvidence) {
        this.matchEvidence = matchEvidence;
    }

    public String getTerminologyVersion() {
        return terminologyVersion;
    }

    public void setTerminologyVersion(String terminologyVersion) {
        this.terminologyVersion = terminologyVersion;
    }

    public String getIcd11Code() {
        return icd11Code;
    }

    public void setIcd11Code(String icd11Code) {
        this.icd11Code = icd11Code;
    }

    public String getIcd11Title() {
        return icd11Title;
    }

    public void setIcd11Title(String icd11Title) {
        this.icd11Title = icd11Title;
    }

    public String getIcd11Uri() {
        return icd11Uri;
    }

    public void setIcd11Uri(String icd11Uri) {
        this.icd11Uri = icd11Uri;
    }

    public String getIcd11ReleaseId() {
        return icd11ReleaseId;
    }

    public void setIcd11ReleaseId(String icd11ReleaseId) {
        this.icd11ReleaseId = icd11ReleaseId;
    }
}
