package com.hospital.medical.admin.integration.python;

import static org.hamcrest.Matchers.containsString;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;

class PythonServiceClientTests {

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Test
    void rebuildSendsServiceTokenAndParsesPayload() {
        RestClient.Builder builder = RestClient.builder();
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
        PythonServiceClient client = new PythonServiceClient(
                builder.baseUrl("http://python:8080")
                        .defaultHeader(
                                HttpHeaders.AUTHORIZATION, "Bearer internal-token"
                        )
                        .build()
        );

        server.expect(requestTo("http://python:8080/internal/v1/rebuild"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(header(HttpHeaders.AUTHORIZATION, "Bearer internal-token"))
                .andExpect(content().string(containsString("\"file_name\":\"case.pdf\"")))
                .andExpect(content().string(containsString("\"manual_changes\":[]")))
                .andRespond(withSuccess(
                        "{\"contract_version\":1,\"status\":\"success\","
                                + "\"file_name\":\"case.pdf\",\"visit_id\":\"V-TEST\","
                                + "\"report_rows\":{\"diagnosis\":[]},"
                                + "\"overlay\":{\"applied_change_ids\":[1],"
                                + "\"orphan_change_ids\":[],\"revision\":1}}",
                        MediaType.APPLICATION_JSON
                ));

        ExtractionPayload payload = client.rebuild(
                objectMapper.createObjectNode().put("patient_internal_id", "P-TEST"),
                "masked text",
                "case.pdf",
                "/tmp/case.pdf",
                objectMapper.createArrayNode(),
                objectMapper.createArrayNode()
        );

        assertEquals("success", payload.status());
        assertEquals("V-TEST", payload.visitId());
        assertEquals(1, payload.overlay().path("applied_change_ids").get(0).asInt());
        server.verify();
    }

    @Test
    void extractSendsMultipartToInternalEndpoint() {
        RestClient.Builder builder = RestClient.builder();
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
        PythonServiceClient client = new PythonServiceClient(
                builder.baseUrl("http://python:8080").build()
        );

        server.expect(requestTo("http://python:8080/internal/v1/extract?mode=fast&bp_llm=true"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().string(containsString("name=\"file\"")))
                .andExpect(content().string(containsString("case.pdf")))
                .andExpect(content().string(containsString("name=\"learned_terms\"")))
                .andExpect(content().string(containsString("name=\"manual_changes\"")))
                .andRespond(withSuccess(
                        "{\"contract_version\":1,\"status\":\"success\","
                                + "\"file_name\":\"case.pdf\",\"patient_id\":\"P-TEST\","
                                + "\"visit_id\":\"V-TEST\"}",
                        MediaType.APPLICATION_JSON
                ));

        ExtractionPayload payload = client.extract(
                "%PDF-1.4".getBytes(java.nio.charset.StandardCharsets.UTF_8),
                "case.pdf",
                "application/pdf",
                "fast",
                true,
                objectMapper.createArrayNode(),
                objectMapper.createArrayNode()
        );

        assertEquals("success", payload.status());
        assertEquals("V-TEST", payload.visitId());
        server.verify();
    }

    @Test
    void rebuildMapsPythonRejectionToServiceException() {
        RestClient.Builder builder = RestClient.builder();
        MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
        PythonServiceClient client = new PythonServiceClient(
                builder.baseUrl("http://python:8080").build()
        );

        server.expect(requestTo("http://python:8080/internal/v1/rebuild"))
                .andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\":\"bad payload\"}"));

        PythonServiceException exception = assertThrows(
                PythonServiceException.class,
                () -> client.rebuild(
                        objectMapper.createObjectNode(), "", "case.pdf", "",
                        objectMapper.createArrayNode(), objectMapper.createArrayNode()
                )
        );

        assertEquals(422, exception.statusCode());
        assertTrue(exception.getMessage().contains("bad payload"));
        server.verify();
    }
}
