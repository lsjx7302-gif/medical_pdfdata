package com.hospital.medical.admin.integration.python;

/**
 * Raised when the stateless Python extraction service rejects a request or is
 * unreachable. The status code mirrors the HTTP status when one was returned.
 */
public class PythonServiceException extends RuntimeException {

    private final int statusCode;

    public PythonServiceException(int statusCode, String message) {
        super(message);
        this.statusCode = statusCode;
    }

    public int statusCode() {
        return statusCode;
    }
}
