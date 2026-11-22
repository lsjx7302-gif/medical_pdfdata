package com.hospital.medical.admin.user;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.sql.Timestamp;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import com.hospital.medical.admin.user.dto.RefreshTokenRow;

/** Executes the user/refresh-token mapper XML against H2 in MySQL mode. */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:user;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/user_mapper_h2.sql")
class UserMapperTests {

    @Autowired
    private UserMapper userMapper;

    @Autowired
    private RefreshTokenMapper refreshTokenMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void userMapperInsertsFindsAndTouchesLogin() {
        assertEquals(0, userMapper.countUsers());
        userMapper.insertUser("admin", "hash-1", "管理员", "ADMIN");
        assertEquals(1, userMapper.countUsers());

        AppUser user = userMapper.selectByUsername("admin");
        assertNotNull(user);
        assertEquals("admin", user.username());
        assertEquals("hash-1", user.passwordHash());
        assertEquals("管理员", user.displayName());
        assertEquals("ADMIN", user.role());
        assertTrue(user.enabled());

        assertNotNull(userMapper.selectById(user.id()));
        assertNull(userMapper.selectByUsername("missing"));
        assertNull(userMapper.selectById(999L));

        userMapper.touchLastLogin(user.id());
        assertNotNull(jdbcTemplate.queryForObject(
                "SELECT last_login_at FROM app_user WHERE id = ?",
                Timestamp.class,
                user.id()
        ));
    }

    @Test
    void refreshTokenMapperInsertsSelectsAndRevokes() {
        Timestamp expiresAt = Timestamp.valueOf("2026-12-31 23:59:59");
        refreshTokenMapper.insertToken(1L, "hash-1", expiresAt);

        RefreshTokenRow row = refreshTokenMapper.selectByHash("hash-1");
        assertNotNull(row);
        assertEquals(1L, row.userId());
        assertEquals(expiresAt.toLocalDateTime(), row.expiresAt());
        assertFalse(row.revoked());

        assertEquals(1, refreshTokenMapper.revokeActive("hash-1"));
        assertEquals(0, refreshTokenMapper.revokeActive("hash-1"));
        assertTrue(refreshTokenMapper.selectByHash("hash-1").revoked());

        refreshTokenMapper.insertToken(1L, "hash-2", expiresAt);
        refreshTokenMapper.revoke("hash-2");
        assertTrue(refreshTokenMapper.selectByHash("hash-2").revoked());

        assertNull(refreshTokenMapper.selectByHash("missing"));
    }
}
