"use client";
import { useCallback, useEffect, useState } from "react";
import { getPendingIdeas } from "@/services/ideaService";
import { useCommitteeStatus } from "@/hooks/use-committee-status";

export function usePendingCount(): number {
  const committeeStatus = useCommitteeStatus();
  const [count, setCount] = useState(0);

  const fetchCount = useCallback(() => {
    if (!committeeStatus.is_reassign_authority) return;
    getPendingIdeas()
      .then((ideas) => setCount(ideas.length))
      .catch(() => {/* silent */});
  }, [committeeStatus.is_reassign_authority]);

  useEffect(() => {
    fetchCount();
    const interval = setInterval(fetchCount, 30_000);
    return () => clearInterval(interval);
  }, [fetchCount]);

  return count;
}
