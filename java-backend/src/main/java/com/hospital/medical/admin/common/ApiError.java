package com.hospital.medical.admin.common;

import java.util.Map;

/** Stable error envelope consumed by the frontend. */
public record ApiError(
        String code,
        String message,
        Map<String, Object> details
) {
}
