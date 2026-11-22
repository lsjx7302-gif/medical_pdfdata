package com.hospital.medical.admin.user;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

/**
 * Creates the first admin account when the user table is empty. The password
 * comes from MEDICAL_ADMIN_BOOTSTRAP_PASSWORD; the default is only for local
 * development and must be changed immediately in any shared environment.
 */
@Component
@ConditionalOnProperty(
        name = "medical.admin.bootstrap.enabled",
        havingValue = "true",
        matchIfMissing = true
)
public class BootstrapAdminInitializer implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(BootstrapAdminInitializer.class);

    private final UserMapper users;
    private final PasswordEncoder passwordEncoder;
    private final String username;
    private final String password;

    public BootstrapAdminInitializer(
            UserMapper users,
            PasswordEncoder passwordEncoder,
            @Value("${medical.admin.bootstrap.username:admin}") String username,
            @Value("${medical.admin.bootstrap.password:admin123}") String password
    ) {
        this.users = users;
        this.passwordEncoder = passwordEncoder;
        this.username = username;
        this.password = password;
    }

    @Override
    public void run(ApplicationArguments args) {
        if (users.countUsers() > 0) {
            return;
        }

        users.insertUser(
                username, passwordEncoder.encode(password), "系统管理员", "ADMIN"
        );
        log.warn(
                "Created bootstrap admin '{}'. If the default password was used, "
                        + "change it immediately (MEDICAL_ADMIN_BOOTSTRAP_PASSWORD).",
                username
        );
    }
}
