package com.hospital.medical.admin.rebuild.dto;

/** Optional body for a rebuild request. */
public record RebuildRequest(
        Long reviewTaskId,
        String comment
) {
}
