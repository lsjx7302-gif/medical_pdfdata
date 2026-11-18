package com.hospital.medical.admin.security;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.List;

import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;

import com.hospital.medical.admin.user.AppUser;
import com.nimbusds.jose.jwk.source.ImmutableSecret;

class JwtServiceTests {

    private static final String SECRET = "test-only-secret-32-bytes-minimum-value";

    @Test
    void issuesTokenWithRoleAndUserClaims() {
        SecretKey key = new SecretKeySpec(
                SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"
        );
        JwtEncoder encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
        JwtDecoder decoder = NimbusJwtDecoder.withSecretKey(key)
                .macAlgorithm(MacAlgorithm.HS256)
                .build();
        JwtService service = new JwtService(encoder, 3600);

        AppUser user = new AppUser(7L, "doctor", "hash", "医生", "REVIEWER", true);
        Jwt jwt = decoder.decode(service.issue(user));

        assertEquals("7", jwt.getSubject());
        assertEquals("doctor", jwt.getClaimAsString("username"));
        assertEquals(List.of("REVIEWER"), jwt.getClaimAsStringList("roles"));
        assertTrue(jwt.getExpiresAt().isAfter(jwt.getIssuedAt()));
    }
}
