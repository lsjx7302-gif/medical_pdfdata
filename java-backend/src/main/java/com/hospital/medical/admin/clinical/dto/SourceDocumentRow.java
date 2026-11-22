package com.hospital.medical.admin.clinical.dto;

/** Values for one source_document row. */
public record SourceDocumentRow(
        String sourceDocumentId,
        String patientId,
        String visitId,
        String fileName,
        String pdfPath,
        String documentType,
        String rawTextHash
) {
}
