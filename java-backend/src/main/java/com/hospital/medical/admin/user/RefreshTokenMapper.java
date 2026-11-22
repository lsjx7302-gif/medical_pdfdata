package com.hospital.medical.admin.user;

import java.sql.Timestamp;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.user.dto.RefreshTokenRow;

/** Refresh tokens are stored as SHA-256 hashes; the raw token never reaches MySQL. */
@Mapper
public interface RefreshTokenMapper {

    int insertToken(
            @Param("userId") long userId,
            @Param("tokenHash") String tokenHash,
            @Param("expiresAt") Timestamp expiresAt
    );

    RefreshTokenRow selectByHash(@Param("tokenHash") String tokenHash);

    /** Atomically consumes a token during rotation. Returns 0 when already used. */
    int revokeActive(@Param("tokenHash") String tokenHash);

    int revoke(@Param("tokenHash") String tokenHash);
}
