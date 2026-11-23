package com.hospital.medical.admin.user;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

/**
 * End-to-end admin user management against a temporary MySQL database.
 *
 * Run with:
 *   MEDICAL_USER_ADMIN_TEST=true
 *   SPRING_FLYWAY_ENABLED=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_auth_test...
 *   MEDICAL_ADMIN_BOOTSTRAP_ENABLED=true
 *   MEDICAL_ADMIN_BOOTSTRAP_PASSWORD=secret123
 *   mvn test -Dtest=UserAdminIntegrationTests
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@EnabledIfEnvironmentVariable(named = "MEDICAL_USER_ADMIN_TEST", matches = "true")
class UserAdminIntegrationTests {

    @Autowired
    private TestRestTemplate restTemplate;

    @Test
    @SuppressWarnings("unchecked")
    void adminCreatesAssignsAndDisablesAUser() throws Exception {
        ResponseEntity<Map> login = restTemplate.postForEntity(
                "/api/v1/auth/login",
                Map.of("username", "admin", "password", "secret123"),
                Map.class
        );
        assertEquals(HttpStatus.OK, login.getStatusCode());
        String adminToken = (String) login.getBody().get("accessToken");
        Map<String, Object> admin = (Map<String, Object>) login.getBody().get("user");
        long adminId = ((Number) admin.get("id")).longValue();
        HttpHeaders adminHeaders = bearer(adminToken);

        String username = "viewer-" + System.currentTimeMillis();
        ResponseEntity<Map> created = restTemplate.exchange(
                "/api/v1/users",
                HttpMethod.POST,
                new HttpEntity<>(Map.of(
                        "username", username,
                        "password", "viewer123",
                        "displayName", "Viewer",
                        "role", "VIEWER"
                ), adminHeaders),
                Map.class
        );
        assertEquals(HttpStatus.CREATED, created.getStatusCode());
        long userId = ((Number) created.getBody().get("id")).longValue();

        ResponseEntity<Map> viewerLogin = restTemplate.postForEntity(
                "/api/v1/auth/login",
                Map.of("username", username, "password", "viewer123"),
                Map.class
        );
        assertEquals(HttpStatus.OK, viewerLogin.getStatusCode());
        String viewerToken = (String) viewerLogin.getBody().get("accessToken");

        ResponseEntity<String> forbidden = restTemplate.exchange(
                "/api/v1/users",
                HttpMethod.GET,
                new HttpEntity<>(bearer(viewerToken)),
                String.class
        );
        assertEquals(HttpStatus.FORBIDDEN, forbidden.getStatusCode());

        assertEquals(
                200,
                patch("/api/v1/users/" + userId, adminToken, "{\"role\":\"REVIEWER\"}")
        );
        assertEquals("REVIEWER", userById(adminHeaders, userId).get("role"));

        assertEquals(
                200,
                patch("/api/v1/users/" + userId, adminToken, "{\"enabled\":false}")
        );
        assertEquals(Boolean.FALSE, userById(adminHeaders, userId).get("enabled"));

        assertEquals(401, postJson(
                "/api/v1/auth/login",
                "{\"username\":\"" + username + "\",\"password\":\"viewer123\"}"
        ));

        assertEquals(
                409,
                patch("/api/v1/users/" + adminId, adminToken, "{\"enabled\":false}")
        );
    }

    private HttpHeaders bearer(String token) {
        HttpHeaders headers = new HttpHeaders();
        headers.setBearerAuth(token);
        return headers;
    }

    private Map<String, Object> userById(HttpHeaders headers, long id) {
        ResponseEntity<List<Map<String, Object>>> users = restTemplate.exchange(
                "/api/v1/users",
                HttpMethod.GET,
                new HttpEntity<>(headers),
                new ParameterizedTypeReference<>() {
                }
        );
        return users.getBody().stream()
                .filter(user -> ((Number) user.get("id")).longValue() == id)
                .findFirst()
                .orElseThrow();
    }

    private int patch(String path, String token, String body) throws Exception {
        HttpRequest request = HttpRequest.newBuilder(
                        URI.create(restTemplate.getRootUri() + path))
                .header("Authorization", "Bearer " + token)
                .header("Content-Type", "application/json")
                .method("PATCH", HttpRequest.BodyPublishers.ofString(body))
                .build();
        return HttpClient.newHttpClient()
                .send(request, HttpResponse.BodyHandlers.ofString())
                .statusCode();
    }

    private int postJson(String path, String body) throws Exception {
        HttpRequest request = HttpRequest.newBuilder(
                        URI.create(restTemplate.getRootUri() + path))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body))
                .build();
        return HttpClient.newHttpClient()
                .send(request, HttpResponse.BodyHandlers.ofString())
                .statusCode();
    }
}
