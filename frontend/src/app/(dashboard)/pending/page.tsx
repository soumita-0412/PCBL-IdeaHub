"use client";

import { useEffect, useState } from "react";
import axios from "axios";
import { Clock, UserCheck, X, Check } from "lucide-react";
import { getPendingIdeas, assignIdea } from "@/services/ideaService";
import { UserSearchPicker } from "@/components/ui/UserSearchPicker";
import { useCommitteeStatus } from "@/hooks/use-committee-status";
import type { IdeaResponse } from "@/types/idea";
import type { CommitteePerson } from "@/services/categoryService";
import styles from "./pending.module.css";

function apiErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const msg = (err.response?.data as { error?: { message?: string } } | undefined)?.error?.message;
    if (msg) return msg;
  }
  return fallback;
}

function IdeaAssignRow({
  idea,
  onAssigned,
}: {
  idea: IdeaResponse;
  onAssigned: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [lead, setLead] = useState<CommitteePerson[]>([]);
  const [members, setMembers] = useState<CommitteePerson[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canAssign = lead.length === 1 && !saving;

  const handleAssign = async () => {
    if (!canAssign) return;
    setSaving(true);
    setError(null);
    try {
      await assignIdea(idea.id, { lead: lead[0]!, members });
      onAssigned(idea.id);
    } catch (err) {
      setError(apiErrorMessage(err, "Failed to assign. Please try again."));
      setSaving(false);
    }
  };

  const cancel = () => {
    setExpanded(false);
    setLead([]);
    setMembers([]);
    setError(null);
  };

  return (
    <div className={styles.ideaRow}>
      <div className={styles.ideaRowHeader}>
        <div className={styles.ideaInfo}>
          <span className={styles.submissionNum}>{idea.submission_number}</span>
          <span className={styles.ideaTitle}>{idea.idea_title ?? idea.problem}</span>
          <span className={styles.categoryBadge}>{idea.category}</span>
          <span className={styles.submitterName}>{idea.submitter_name}</span>
        </div>
        <div className={styles.ideaActions}>
          {!expanded ? (
            <button
              type="button"
              className={styles.assignBtn}
              onClick={() => setExpanded(true)}
            >
              <UserCheck size={13} /> Assign
            </button>
          ) : (
            <button
              type="button"
              className={styles.cancelAssignBtn}
              onClick={cancel}
            >
              <X size={13} /> Close
            </button>
          )}
        </div>
      </div>

      {expanded && (
        <div className={styles.assignPanel}>
          <p className={styles.assignPanelTitle}>
            <UserCheck size={14} /> Assign Reviewer
          </p>
          <UserSearchPicker
            label="Committee Lead"
            icon={<UserCheck size={13} />}
            selected={lead}
            onChange={setLead}
            maxSelections={1}
          />
          <UserSearchPicker
            label="Committee Members (optional)"
            icon={<UserCheck size={13} />}
            selected={members}
            onChange={setMembers}
            maxSelections={3}
          />
          {error && <p className={styles.warning}>{error}</p>}
          <div className={styles.assignFooter}>
            <button
              type="button"
              className={styles.saveAssignBtn}
              onClick={() => void handleAssign()}
              disabled={!canAssign}
            >
              <Check size={13} /> {saving ? "Assigning…" : "Confirm Assignment"}
            </button>
            <button type="button" className={styles.cancelAssignBtn} onClick={cancel}>
              <X size={13} /> Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function PendingPage() {
  const committeeStatus = useCommitteeStatus();
  const [ideas, setIdeas] = useState<IdeaResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);

  const fetchIdeas = async () => {
    setLoading(true);
    setFetchError(null);
    try {
      const data = await getPendingIdeas();
      setIdeas(data);
    } catch {
      setFetchError("Failed to load pending ideas.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (committeeStatus.isReady && !committeeStatus.is_reassign_authority) return;
    void fetchIdeas();
  }, [committeeStatus.isReady, committeeStatus.is_reassign_authority]);

  if (committeeStatus.isReady && !committeeStatus.is_reassign_authority) {
    return (
      <main className={styles.container}>
        <div className={styles.inner}>
          <p className={styles.emptyMsg}>You do not have reassign authority for any category.</p>
        </div>
      </main>
    );
  }

  return (
    <main className={styles.container}>
      <div className={styles.inner}>
        <div className={styles.pageHeader}>
          <h1 className={styles.pageTitle}>
            <Clock size={16} className={styles.pageTitleIcon} />
            Pending Assignment
          </h1>
          <p className={styles.pageSubtitle}>
            Ideas awaiting a reviewer assignment
          </p>
        </div>

        {loading ? (
          <p className={styles.emptyMsg}>Loading…</p>
        ) : fetchError ? (
          <div>
            <p className={styles.warning}>{fetchError}</p>
            <button className={styles.assignBtn} onClick={() => void fetchIdeas()} type="button">
              Retry
            </button>
          </div>
        ) : ideas.length === 0 ? (
          <p className={styles.emptyMsg}>No ideas pending assignment.</p>
        ) : (
          <div className={styles.ideaList}>
            {ideas.map((idea) => (
              <IdeaAssignRow
                key={idea.id}
                idea={idea}
                onAssigned={(id) => setIdeas((prev) => prev.filter((i) => i.id !== id))}
              />
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
