import { apiClient } from "@/lib/api/axiosInstance";
import type { IdeaCreate, IdeaL2ReviewUpdate, IdeaListItem, IdeaResponse, IdeaReviewUpdate } from "@/types/idea";
import type { CommitteePerson } from "@/services/categoryService";

export interface IdeaStats {
  total: number;
  in_review: number;
  approved: number;
}

interface Apienvelope<T> {
  success: boolean;
  data: T;
}

export async function submitIdea(payload: IdeaCreate): Promise<IdeaResponse> {
  const { data } = await apiClient.post<Apienvelope<IdeaResponse>>("/ideas", payload);
  return data.data;
}

export async function getMyIdeas(): Promise<IdeaListItem[]> {
  const { data } = await apiClient.get<Apienvelope<IdeaListItem[]>>("/ideas/mine");
  return data.data;
}

export async function getIdeaById(id: string): Promise<IdeaResponse> {
  const { data } = await apiClient.get<Apienvelope<IdeaResponse>>(`/ideas/${id}`);
  return data.data;
}

export async function getMyStats(): Promise<IdeaStats> {
  const { data } = await apiClient.get<Apienvelope<IdeaStats>>("/ideas/stats");
  return data.data;
}

export async function getAllIdeas(showAll = false): Promise<IdeaResponse[]> {
  const { data } = await apiClient.get<Apienvelope<IdeaResponse[]>>("/ideas", {
    params: showAll ? { all: true } : undefined,
  });
  return data.data;
}

export async function reviewIdea(id: string, payload: IdeaReviewUpdate): Promise<IdeaResponse> {
  const { data } = await apiClient.patch<Apienvelope<IdeaResponse>>(`/ideas/${id}/review`, payload);
  return data.data;
}

export async function l2ReviewIdea(id: string, payload: IdeaL2ReviewUpdate): Promise<IdeaResponse> {
  const { data } = await apiClient.patch<Apienvelope<IdeaResponse>>(`/ideas/${id}/l2-review`, payload);
  return data.data;
}

export async function getPendingIdeas(): Promise<IdeaResponse[]> {
  const { data } = await apiClient.get<Apienvelope<IdeaResponse[]>>("/ideas/pending-assignment");
  return data.data;
}

export async function assignIdea(
  id: string,
  payload: { lead: CommitteePerson; members: CommitteePerson[] }
): Promise<IdeaResponse> {
  const { data } = await apiClient.patch<Apienvelope<IdeaResponse>>(`/ideas/${id}/assign`, payload);
  return data.data;
}
