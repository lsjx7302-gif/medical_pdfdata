package com.hospital.medical.admin.user;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/** SQL access for app_user. */
@Mapper
public interface UserMapper {

    AppUser selectByUsername(@Param("username") String username);

    AppUser selectById(@Param("id") long id);

    int touchLastLogin(@Param("id") long id);

    long countUsers();

    int insertUser(
            @Param("username") String username,
            @Param("passwordHash") String passwordHash,
            @Param("displayName") String displayName,
            @Param("role") String role
    );
}
