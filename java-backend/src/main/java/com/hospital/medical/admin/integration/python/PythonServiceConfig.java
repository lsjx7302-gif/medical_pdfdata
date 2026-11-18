package com.hospital.medical.admin.integration.python;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

/**
 * Builds the token-authenticated client used for the Python internal API.
 * Keeping the request factory here lets tests bind a mock server to the
 * builder without the client overwriting it afterwards.
 */
@Configuration
public class PythonServiceConfig {

    @Bean
    public RestClient pythonRestClient(
            RestClient.Builder builder,
            @Value("${medical.python.base-url:http://127.0.0.1:8080}") String baseUrl,
            @Value("${medical.python.service-token:}") String serviceToken,
            @Value("${medical.python.timeout-seconds:300}") int timeoutSeconds
    ) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(10_000);
        factory.setReadTimeout((int) Math.min(
                Integer.MAX_VALUE, Math.max(1, timeoutSeconds) * 1000L
        ));
        RestClient.Builder configured = builder
                .baseUrl(baseUrl)
                .requestFactory(factory)
                .defaultHeader(HttpHeaders.ACCEPT, MediaType.APPLICATION_JSON_VALUE);
        if (serviceToken != null && !serviceToken.isBlank()) {
            configured = configured.defaultHeader(
                    HttpHeaders.AUTHORIZATION, "Bearer " + serviceToken
            );
        }
        return configured.build();
    }
}
