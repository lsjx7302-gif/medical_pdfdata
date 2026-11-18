package com.hospital.medical.admin.common;

import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;

/** Extracts the authenticated actor from the JWT used by management APIs. */
public final class CurrentActor {

    private CurrentActor() {
    }

    public static long id(JwtAuthenticationToken authentication) {
        return Long.parseLong(authentication.getToken().getSubject());
    }

    public static String name(JwtAuthenticationToken authentication) {
        String name = authentication.getToken().getClaimAsString("username");
        return name == null ? "" : name;
    }
}
