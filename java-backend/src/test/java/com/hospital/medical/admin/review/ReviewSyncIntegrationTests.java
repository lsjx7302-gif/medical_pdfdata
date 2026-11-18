package com.hospital.medical.admin.review;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.AppUser;

/**
 * Review queue integration test against a populated database with the Flyway
 * management tables. Run with MEDICAL_REVIEW_TEST=true and SPRING_FLYWAY_ENABLED=true.
 */
@SpringBootTest
@AutoConfigureMockMvc
@EnabledIfEnvironmentVariable(named = "MEDICAL_REVIEW_TEST", matches = "true")
class ReviewSyncIntegrationTests {

    @Autowired
    private ReviewSyncService syncService;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private JwtService jwtService;

    @Autowired
    private MockMvc mockMvc;

    @Test
    void syncIsIdempotentAndReviewActionsAreAudited() throws Exception {
        jdbcTemplate.update("DELETE FROM review_action");
        jdbcTemplate.update("DELETE FROM review_task");
        jdbcTemplate.update("DELETE FROM audit_log");

        ReviewSyncService.SyncResult first = syncService.syncAll();
        assertTrue(first.tasksSeen() > 0, "expected uncertainty tasks");
        int taskCount = count("review_task");
        assertTrue(taskCount > 0, "expected persisted tasks");

        syncService.syncAll();
        assertEquals(taskCount, count("review_task"), "sync must be idempotent");

        String token = "Bearer " + jwtService.issue(
                new AppUser(1L, "reviewer", "hash", "Reviewer", "REVIEWER", true)
        );
        mockMvc.perform(get("/api/v1/reviews").header("Authorization", token))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(taskCount));

        long taskId = jdbcTemplate.queryForObject(
                "SELECT id FROM review_task ORDER BY priority, id LIMIT 1",
                Long.class
        );

        mockMvc.perform(
                        post("/api/v1/reviews/" + taskId + "/claim")
                                .header("Authorization", token)
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("CLAIMED"));

        mockMvc.perform(
                        post("/api/v1/reviews/" + taskId + "/resolve")
                                .header("Authorization", token)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content("{\"resolution\":\"CONFIRMED_OK\",\"comment\":\"ok\"}")
                )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("RESOLVED"))
                .andExpect(jsonPath("$.resolution").value("CONFIRMED_OK"));

        assertTrue(count("review_action") > 0, "review_action must be written");
        assertTrue(count("audit_log") > 0, "audit_log must be written");
    }

    private int count(String table) {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM " + table, Integer.class
        );
        return value == null ? 0 : value;
    }
}
