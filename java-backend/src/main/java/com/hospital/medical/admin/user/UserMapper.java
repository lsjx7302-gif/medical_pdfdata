package com.hospital.medical.admin.user;

import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.user.dto.UserSummaryRow;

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

    List<UserSummaryRow> selectAll();

    UserSummaryRow selectSummaryById(@Param("id") long id);

    int updateProfile(
            @Param("id") long id,
            @Param("displayName") String displayName,
            @Param("role") String role,
            @Param("enabled") boolean enabled
    );

    int updatePassword(
            @Param("id") long id,
            @Param("passwordHash") String passwordHash
    );

    long countActiveAdmins();
}
