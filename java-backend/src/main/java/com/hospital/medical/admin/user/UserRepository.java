package com.hospital.medical.admin.user;

import java.util.List;
import java.util.Optional;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

@Repository
public class UserRepository {

    private static final RowMapper<AppUser> ROW_MAPPER = (resultSet, rowNum) -> new AppUser(
            resultSet.getLong("id"),
            resultSet.getString("username"),
            resultSet.getString("password_hash"),
            resultSet.getString("display_name"),
            resultSet.getString("role"),
            resultSet.getBoolean("enabled")
    );

    private final JdbcTemplate jdbcTemplate;

    public UserRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public Optional<AppUser> findByUsername(String username) {
        List<AppUser> rows = jdbcTemplate.query(
                "SELECT id, username, password_hash, display_name, role, enabled "
                        + "FROM app_user WHERE username = ?",
                ROW_MAPPER,
                username
        );
        return rows.stream().findFirst();
    }

    public Optional<AppUser> findById(long id) {
        List<AppUser> rows = jdbcTemplate.query(
                "SELECT id, username, password_hash, display_name, role, enabled "
                        + "FROM app_user WHERE id = ?",
                ROW_MAPPER,
                id
        );
        return rows.stream().findFirst();
    }

    public void touchLastLogin(long id) {
        jdbcTemplate.update("UPDATE app_user SET last_login_at = NOW() WHERE id = ?", id);
    }

    public boolean isEmpty() {
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM app_user", Integer.class
        );
        return count == null || count == 0;
    }

    public void insert(String username, String passwordHash, String displayName, String role) {
        jdbcTemplate.update(
                "INSERT INTO app_user "
                        + "(username, password_hash, display_name, role, enabled) "
                        + "VALUES (?, ?, ?, ?, 1)",
                username,
                passwordHash,
                displayName,
                role
        );
    }
}
