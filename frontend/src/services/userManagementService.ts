import { apiClient } from "@/lib/api/axiosInstance";

export interface PrivilegedUser {
  user_id: string;
  name: string;
  email: string;
  role: "ROLE_ADMIN" | "ROLE_SUPER_ADMIN";
}

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

export async function getPrivilegedRoles(): Promise<PrivilegedUser[]> {
  const { data } = await apiClient.get<ApiEnvelope<PrivilegedUser[]>>(
    "/users/privileged-roles"
  );
  return data.data;
}

export async function assignRole(
  user: { user_id: string; name: string; email: string },
  role: "ROLE_ADMIN" | "ROLE_SUPER_ADMIN"
): Promise<void> {
  await apiClient.put("/users/privileged-roles", { ...user, role });
}

export async function removeRole(email: string): Promise<void> {
  await apiClient.delete(
    `/users/privileged-roles/${encodeURIComponent(email)}`
  );
}
