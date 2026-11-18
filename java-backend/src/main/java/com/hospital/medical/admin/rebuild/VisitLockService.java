package com.hospital.medical.admin.rebuild;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.function.Supplier;

import javax.sql.DataSource;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/**
 * Serialises rebuilds per visit. MySQL named locks are connection-scoped, so
 * the acquisition connection is held until the rebuild finishes.
 */
@Service
public class VisitLockService {

    private static final int LOCK_TIMEOUT_SECONDS = 30;

    private final DataSource dataSource;

    public VisitLockService(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    public <T> T withLock(String visitId, Supplier<T> action) {
        String lockName = lockName(visitId);
        try (Connection connection = dataSource.getConnection()) {
            boolean acquired;
            try (PreparedStatement statement = connection.prepareStatement(
                    "SELECT GET_LOCK(?, ?)"
            )) {
                statement.setString(1, lockName);
                statement.setInt(2, LOCK_TIMEOUT_SECONDS);
                try (ResultSet resultSet = statement.executeQuery()) {
                    acquired = resultSet.next() && resultSet.getInt(1) == 1;
                }
            }
            if (!acquired) {
                throw new ResponseStatusException(
                        HttpStatus.CONFLICT,
                        "another rebuild is already running for this visit"
                );
            }
            try {
                return action.get();
            } finally {
                try (PreparedStatement release = connection.prepareStatement(
                        "SELECT RELEASE_LOCK(?)"
                )) {
                    release.setString(1, lockName);
                    release.executeQuery();
                }
            }
        } catch (SQLException exception) {
            throw new ResponseStatusException(
                    HttpStatus.SERVICE_UNAVAILABLE,
                    "cannot acquire the rebuild lock",
                    exception
            );
        }
    }

    /**
     * MySQL lock names are limited to 64 characters; hash long visit ids so
     * the name stays stable and within the limit.
     */
    private String lockName(String visitId) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-1")
                    .digest(visitId.getBytes(StandardCharsets.UTF_8));
            StringBuilder name = new StringBuilder("medical:visit:");
            for (byte value : digest) {
                name.append(String.format("%02x", value));
            }
            return name.toString();
        } catch (NoSuchAlgorithmException exception) {
            String fallback = "medical:visit:" + visitId;
            return fallback.substring(0, Math.min(64, fallback.length()));
        }
    }
}
