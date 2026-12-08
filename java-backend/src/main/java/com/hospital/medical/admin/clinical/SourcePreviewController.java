package com.hospital.medical.admin.clinical;

import java.nio.charset.StandardCharsets;
import java.util.Map;

import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/visits")
@PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
public class SourcePreviewController {

    private final SourcePreviewService previewService;

    public SourcePreviewController(SourcePreviewService previewService) {
        this.previewService = previewService;
    }

    @GetMapping("/{visitId}/source-text")
    public Map<String, Object> sourceText(@PathVariable String visitId) {
        return previewService.sourceText(visitId);
    }

    @GetMapping("/{visitId}/source-pdf")
    public ResponseEntity<byte[]> sourcePdf(@PathVariable String visitId) {
        SourcePreviewService.SourcePdf pdf =
                previewService.sourcePdf(visitId);
        ContentDisposition disposition = ContentDisposition.inline()
                .filename(pdf.fileName(), StandardCharsets.UTF_8)
                .build();
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, disposition.toString())
                .contentType(MediaType.APPLICATION_PDF)
                .body(pdf.content());
    }
}
