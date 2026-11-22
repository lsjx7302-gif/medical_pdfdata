package com.hospital.medical.admin.user;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

/**
 * End-to-end bootstrap/login test against a temporary MySQL database.
 *
 * Run with:
 *   MEDICAL_AUTH_TEST=true
 *   SPRING_FLYWAY_ENABLED=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_auth_test...
 *   MEDICAL_ADMIN_BOOTSTRAP_ENABLED=true
 *   MEDICAL_ADMIN_BOOTSTRAP_PASSWORD=secret123
 *   mvn test -Dtest=AuthBootstrapIntegrationTests
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@EnabledIfEnvironmentVariable(named = "MEDICAL_AUTH_TEST", matches = "true")
class AuthBootstrapIntegrationTests {

    @Autowired
    private TestRestTemplate restTemplate;

    @Test
    void bootstrapAdminCanLoginAndReadMe() throws Exception {
        ResponseEntity<Map> login = restTemplate.postForEntity(
                "/api/v1/auth/login",
                Map.of("username", "admin", "password", "secret123"),
                Map.class
        );
        assertEquals(HttpStatus.OK, login.getStatusCode());
        assertNotNull(login.getBody());
        String token = (String) login.getBody().get("accessToken");
        assertNotNull(token);

        HttpHeaders headers = new HttpHeaders();
        headers.setBearerAuth(token);
        ResponseEntity<Map> me = restTemplate.exchange(
                "/api/v1/auth/me",
                HttpMethod.GET,
                new HttpEntity<>(headers),
                Map.class
        );
        assertEquals(HttpStatus.OK, me.getStatusCode());
        assertNotNull(me.getBody());
        assertEquals("admin", me.getBody().get("username"));
        assertEquals("ADMIN", me.getBody().get("role"));

        String refreshToken = (String) login.getBody().get("refreshToken");
        assertNotNull(refreshToken);

        ResponseEntity<Map> refreshed = restTemplate.postForEntity(
                "/api/v1/auth/refresh",
                Map.of("refreshToken", refreshToken),
                Map.class
        );
        assertEquals(HttpStatus.OK, refreshed.getStatusCode());
        assertNotNull(refreshed.getBody());
        String rotatedToken = (String) refreshed.getBody().get("refreshToken");
        assertNotNull(rotatedToken);

        ResponseEntity<Map> logout = restTemplate.postForEntity(
                "/api/v1/auth/logout",
                Map.of("refreshToken", rotatedToken),
                Map.class
        );
        assertEquals(HttpStatus.OK, logout.getStatusCode());

        // The JDK HttpURLConnection retries streamed POSTs on 401 with a
        // WWW-Authenticate header and throws HttpRetryException; use the
        // modern client so the 401 response can be asserted directly.
        HttpResponse<String> reused = HttpClient.newHttpClient().send(
                HttpRequest.newBuilder(
                                URI.create(restTemplate.getRootUri()
                                        + "/api/v1/auth/refresh"))
                        .header("Content-Type", "application/json")
                        .POST(HttpRequest.BodyPublishers.ofString(
                                "{\"refreshToken\":\"" + rotatedToken + "\"}"))
                        .build(),
                HttpResponse.BodyHandlers.ofString()
        );
        assertEquals(HttpStatus.UNAUTHORIZED.value(), reused.statusCode());
    }
}
