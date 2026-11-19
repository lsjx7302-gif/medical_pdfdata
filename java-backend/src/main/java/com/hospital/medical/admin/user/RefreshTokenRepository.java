package com.hospital.medical.admin.user;

import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/** Refresh tokens are stored as SHA-256 hashes; the raw token never reaches MySQL. */
@Repository
public class RefreshTokenRepository {

    private final JdbcTemplate jdbcTemplate;

    public RefreshTokenRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public void save(long userId, String tokenHash, LocalDateTime expiresAt) {
        jdbcTemplate.update(
                "INSERT INTO app_refresh_token "
                        + "(user_id, token_hash, expires_at, revoked) VALUES (?, ?, ?, 0)",
                userId,
                tokenHash,
                Timestamp.valueOf(expiresAt)
        );
    }

    public Optional<RefreshTokenRow> findByHash(String tokenHash) {
        List<RefreshTokenRow> rows = jdbcTemplate.query(
                "SELECT id, user_id, expires_at, revoked "
                        + "FROM app_refresh_token WHERE token_hash = ?",
                (resultSet, rowNum) -> new RefreshTokenRow(
                        resultSet.getLong("id"),
                        resultSet.getLong("user_id"),
                        resultSet.getTimestamp("expires_at").toLocalDateTime(),
                        resultSet.getBoolean("revoked")
                ),
                tokenHash
        );
        return rows.stream().findFirst();
    }

    /** Atomically consumes a token during rotation. Returns 0 when already used. */
    public int revokeActive(String tokenHash) {
        return jdbcTemplate.update(
                "UPDATE app_refresh_token SET revoked = 1 "
                        + "WHERE token_hash = ? AND revoked = 0",
                tokenHash
        );
    }

    public void revoke(String tokenHash) {
        jdbcTemplate.update(
                "UPDATE app_refresh_token SET revoked = 1 WHERE token_hash = ?",
                tokenHash
        );
    }

    public record RefreshTokenRow(
            long id,
            long userId,
            LocalDateTime expiresAt,
            boolean revoked
    ) {
    }
}
