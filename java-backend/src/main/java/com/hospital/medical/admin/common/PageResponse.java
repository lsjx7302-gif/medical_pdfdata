package com.hospital.medical.admin.common;

import java.util.List;

public record PageResponse<T>(
        long total,
        int limit,
        int offset,
        List<T> items
) {
}
