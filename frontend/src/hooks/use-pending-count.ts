"use client";
import { useCallback, useEffect, useState } from "react";
import { getPendingIdeas } from "@/services/ideaService";
import { useCommitteeStatus } from "@/hooks/use-committee-status";
import { useAuthStore } from "@/stores/auth.store";
import { Roles } from "@/constants/roles";

export function usePendingCount(): number {
  const committeeStatus = useCommitteeStatus();
  const userRole = useAuthStore((s) => s.userProfile?.role ?? "");
  const canSeePending = committeeStatus.is_reassign_authority || userRole === Roles.SUPER_ADMIN;
  const [count, setCount] = useState(0);

  const fetchCount = useCallback(() => {
    if (!canSeePending) return;
    getPendingIdeas()
      .then((ideas) => setCount(ideas.length))
      .catch(() => {/* silent */});
  }, [canSeePending]);

  useEffect(() => {
    fetchCount();
    const interval = setInterval(fetchCount, 30_000);
    return () => clearInterval(interval);
  }, [fetchCount]);

  return count;
}
