export const API_BASE = '/api';

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {'Content-Type': 'application/json', ...(init?.headers ?? {})},
    cache: 'no-store',
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({detail: response.statusText}));
    const message = typeof problem.detail === 'string' ? problem.detail : problem.detail?.message ?? JSON.stringify(problem.detail ?? problem);
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export type Project = {id: string; campaign_id: string; name: string; format: string; platform: string; state: string; content_declaration: string; current_script_id?: string; storyboard_id?: string; estimated_cost: number; actual_cost: number};
export type Campaign = {id: string; name: string; goal: string; funnel_stage: string; pain_or_desire: string; cta: string; hypothesis: string; platforms: string[]; formats: string[]; status: string};
export type Brand = {id: string; name: string; description: string; voice: string[]};
export type Product = {id: string; brand_id: string; name: string; problem_solved: string};
export type Audience = {id: string; brand_id: string; name: string; pains: string[]};
export type Offer = {id: string; product_id: string; name: string; cta: string};
