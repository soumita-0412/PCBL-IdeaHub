"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import axios from "axios";
import { Shield, UserPlus, X } from "lucide-react";
import { useAuthStore } from "@/stores/auth.store";
import { Roles } from "@/constants/roles";
import { UserSearchPicker } from "@/components/ui/UserSearchPicker";
import {
  getPrivilegedRoles,
  assignRole,
  removeRole,
  type PrivilegedUser,
} from "@/services/userManagementService";
import type { CommitteePerson } from "@/services/categoryService";
import styles from "./user-management.module.css";

function apiErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const msg = (err.response?.data as { error?: { message?: string } } | undefined)
      ?.error?.message;
    if (msg) return msg;
  }
  return fallback;
}

export default function UserManagementPage() {
  const router = useRouter();
  const userProfile = useAuthStore((s) => s.userProfile);

  // Guard — Super Admin only
  useEffect(() => {
    if (userProfile && userProfile.role !== Roles.SUPER_ADMIN) {
      router.replace("/forbidden");
    }
  }, [userProfile, router]);

  // ── Assign Role state ────────────────────────────────────────────────────
  const [selectedUser, setSelectedUser] = useState<CommitteePerson[]>([]);
  const [selectedRole, setSelectedRole] = useState<"ROLE_ADMIN" | "ROLE_SUPER_ADMIN">(
    "ROLE_ADMIN"
  );
  const [assigning, setAssigning] = useState(false);
  const [assignSuccess, setAssignSuccess] = useState("");
  const [assignError, setAssignError] = useState("");

  // ── Privileged users list ────────────────────────────────────────────────
  const [users, setUsers] = useState<PrivilegedUser[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(true);

  async function fetchUsers() {
    try {
      const data = await getPrivilegedRoles();
      setUsers(data);
    } catch {
      // silently ignore list fetch errors
    } finally {
      setLoadingUsers(false);
    }
  }

  useEffect(() => {
    void fetchUsers();
  }, []);

  async function handleAssign() {
    if (!selectedUser[0]) return;
    setAssigning(true);
    setAssignSuccess("");
    setAssignError("");
    try {
      await assignRole(
        {
          user_id: selectedUser[0].user_id,
          name: selectedUser[0].name,
          email: selectedUser[0].email,
        },
        selectedRole
      );
      setAssignSuccess(`Role assigned to ${selectedUser[0].name}.`);
      setSelectedUser([]);
      await fetchUsers();
    } catch (err) {
      setAssignError(apiErrorMessage(err, "Failed to assign role. Please try again."));
    } finally {
      setAssigning(false);
    }
  }

  async function handleRemove(email: string, name: string) {
    try {
      await removeRole(email);
      setUsers((prev) => prev.filter((u) => u.email !== email));
    } catch {
      setAssignError(`Failed to remove role for ${name}.`);
    }
  }

  const superAdmins = users.filter((u) => u.role === "ROLE_SUPER_ADMIN");
  const admins = users.filter((u) => u.role === "ROLE_ADMIN");

  if (!userProfile || userProfile.role !== Roles.SUPER_ADMIN) return null;

  return (
    <div className={styles.container}>
      <div className={styles.inner}>

        {/* Page header */}
        <div className={styles.pageHeader}>
          <h1 className={styles.pageTitle}>
            <Shield size={18} className={styles.pageTitleIcon} />
            User Management
          </h1>
          <p className={styles.pageSubtitle}>
            Assign Admin or Super Admin roles to users. Changes take effect on their next login.
          </p>
        </div>

        {/* Assign Role card */}
        <div className={styles.card}>
          <p className={styles.cardTitle}>
            <UserPlus size={15} /> Assign Role
          </p>

          <UserSearchPicker
            label="Search user by name or email"
            selected={selectedUser}
            onChange={setSelectedUser}
            maxSelections={1}
          />

          <div className={styles.roleBtnRow}>
            <button
              type="button"
              className={`${styles.roleBtn} ${selectedRole === "ROLE_ADMIN" ? styles.roleBtnActive : ""}`}
              onClick={() => setSelectedRole("ROLE_ADMIN")}
            >
              Admin
            </button>
            <button
              type="button"
              className={`${styles.roleBtn} ${selectedRole === "ROLE_SUPER_ADMIN" ? styles.roleBtnActive : ""}`}
              onClick={() => setSelectedRole("ROLE_SUPER_ADMIN")}
            >
              Super Admin
            </button>
          </div>

          {assignSuccess && <p className={styles.successMsg}>{assignSuccess}</p>}
          {assignError && <p className={styles.errorMsg}>{assignError}</p>}

          <button
            type="button"
            className={styles.assignBtn}
            disabled={!selectedUser[0] || assigning}
            onClick={() => void handleAssign()}
          >
            <UserPlus size={14} />
            {assigning ? "Assigning…" : "Assign Role"}
          </button>
        </div>

        {/* Privileged Users card */}
        <div className={styles.card}>
          <p className={styles.cardTitle}>
            <Shield size={15} /> Privileged Users
          </p>

          {loadingUsers ? (
            <p className={styles.emptyMsg}>Loading…</p>
          ) : (
            <>
              {/* Super Admins */}
              <div>
                <p className={styles.groupLabel}>Super Admins</p>
                {superAdmins.length === 0 ? (
                  <p className={styles.emptyMsg}>No super admins assigned yet.</p>
                ) : (
                  <div className={styles.userList}>
                    {superAdmins.map((u) => (
                      <UserRow key={u.email} user={u} onRemove={(email, name) => void handleRemove(email, name)} />
                    ))}
                  </div>
                )}
              </div>

              {/* Admins */}
              <div>
                <p className={styles.groupLabel}>Admins</p>
                {admins.length === 0 ? (
                  <p className={styles.emptyMsg}>No admins assigned yet.</p>
                ) : (
                  <div className={styles.userList}>
                    {admins.map((u) => (
                      <UserRow key={u.email} user={u} onRemove={(email, name) => void handleRemove(email, name)} />
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

      </div>
    </div>
  );
}

function UserRow({
  user,
  onRemove,
}: {
  user: PrivilegedUser;
  onRemove: (email: string, name: string) => void;
}) {
  const initial = user.name.trim().charAt(0).toUpperCase();
  const isSuperAdmin = user.role === "ROLE_SUPER_ADMIN";

  return (
    <div className={styles.userRow}>
      <div className={styles.avatar}>{initial}</div>
      <div className={styles.userInfo}>
        <span className={styles.userName}>{user.name}</span>
        <span className={styles.userEmail}>{user.email}</span>
      </div>
      <span
        className={`${styles.roleBadge} ${
          isSuperAdmin ? styles.roleBadgeSuperAdmin : styles.roleBadgeAdmin
        }`}
      >
        {isSuperAdmin ? "Super Admin" : "Admin"}
      </span>
      <button
        type="button"
        className={styles.removeBtn}
        onClick={() => void onRemove(user.email, user.name)}
        title="Remove role"
      >
        <X size={12} />
      </button>
    </div>
  );
}
