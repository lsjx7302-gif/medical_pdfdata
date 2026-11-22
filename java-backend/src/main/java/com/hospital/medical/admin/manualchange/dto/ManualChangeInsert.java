package com.hospital.medical.admin.manualchange.dto;

/**
 * Mutable insert parameter: MyBatis writes the generated id back into
 * {@link #id}, which a record cannot accept.
 */
public class ManualChangeInsert {

    private Long id;
    private String entityType;
    private String entityKey;
    private String fallbackKey;
    private String patientId;
    private String visitId;
    private String fileName;
    private String operation;
    private String targetLayer;
    private String payloadJson;
    private String identityJson;
    private Long sourceReviewTaskId;
    private long createdBy;
    private long updatedBy;
    private String commentText;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getEntityType() {
        return entityType;
    }

    public void setEntityType(String entityType) {
        this.entityType = entityType;
    }

    public String getEntityKey() {
        return entityKey;
    }

    public void setEntityKey(String entityKey) {
        this.entityKey = entityKey;
    }

    public String getFallbackKey() {
        return fallbackKey;
    }

    public void setFallbackKey(String fallbackKey) {
        this.fallbackKey = fallbackKey;
    }

    public String getPatientId() {
        return patientId;
    }

    public void setPatientId(String patientId) {
        this.patientId = patientId;
    }

    public String getVisitId() {
        return visitId;
    }

    public void setVisitId(String visitId) {
        this.visitId = visitId;
    }

    public String getFileName() {
        return fileName;
    }

    public void setFileName(String fileName) {
        this.fileName = fileName;
    }

    public String getOperation() {
        return operation;
    }

    public void setOperation(String operation) {
        this.operation = operation;
    }

    public String getTargetLayer() {
        return targetLayer;
    }

    public void setTargetLayer(String targetLayer) {
        this.targetLayer = targetLayer;
    }

    public String getPayloadJson() {
        return payloadJson;
    }

    public void setPayloadJson(String payloadJson) {
        this.payloadJson = payloadJson;
    }

    public String getIdentityJson() {
        return identityJson;
    }

    public void setIdentityJson(String identityJson) {
        this.identityJson = identityJson;
    }

    public Long getSourceReviewTaskId() {
        return sourceReviewTaskId;
    }

    public void setSourceReviewTaskId(Long sourceReviewTaskId) {
        this.sourceReviewTaskId = sourceReviewTaskId;
    }

    public long getCreatedBy() {
        return createdBy;
    }

    public void setCreatedBy(long createdBy) {
        this.createdBy = createdBy;
    }

    public long getUpdatedBy() {
        return updatedBy;
    }

    public void setUpdatedBy(long updatedBy) {
        this.updatedBy = updatedBy;
    }

    public String getCommentText() {
        return commentText;
    }

    public void setCommentText(String commentText) {
        this.commentText = commentText;
    }
}
