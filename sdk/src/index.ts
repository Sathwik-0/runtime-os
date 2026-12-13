/**
 * RuntimeOS TypeScript SDK
 * Client for dispatching tasks and reading results.
 */

export interface SharedContext {
  product_stage?: string;
  environment?: string;
  performance_profile?: string;
  compliance_scope?: string;
  scaling_assumption?: string;
  cost_sensitivity?: string;
  observability_req?: string;
}

export interface TaskPayload {
  project_id: string;
  task: string;
  tier?: 'T0' | 'T1' | 'T2' | 'T3' | 'T4';
  mode?: 'FAST' | 'PRODUCT' | 'AI_SYSTEMS' | 'INFRA' | 'AUDIT';
  shared_context?: SharedContext;
}

export interface Session {
  id: string;
  project_id: string;
  task_summary: string;
  tier: string;
  mode: string;
  status: 'active' | 'completed' | 'failed' | 'escalated';
  total_llm_cost_usd?: number;
  total_duration_ms?: number;
  tool_pass_rate?: number;
  validation_passed?: boolean;
  created_at: string;
  completed_at?: string;
}

export interface MemoryEntry {
  id: string;
  memory_type: string;
  title: string;
  content: string;
  confidence: number;
  evidence_source: string;
  ranked_score: number;
}

export class RuntimeOSClient {
  private supabaseUrl: string;
  private supabaseKey: string;

  constructor(config: { supabaseUrl: string; supabaseKey: string }) {
    this.supabaseUrl = config.supabaseUrl;
    this.supabaseKey = config.supabaseKey;
  }

  /**
   * Dispatch a task to RuntimeOS for processing.
   * Calls the dispatch_task SQL function (supabase/functions.sql), which
   * enqueues the task on pgmq's task_queue. Requires the service role key.
   */
  async dispatch(payload: TaskPayload): Promise<{ queued: boolean; msg_id: number }> {
    const response = await fetch(`${this.supabaseUrl}/rest/v1/rpc/dispatch_task`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'apikey': this.supabaseKey,
        'Authorization': `Bearer ${this.supabaseKey}`,
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const detail = await response.text().catch(() => '');
      throw new Error(`Dispatch failed: ${response.status} ${response.statusText} ${detail}`.trim());
    }
    const msgId = (await response.json()) as number;
    return { queued: true, msg_id: msgId };
  }

  /**
   * Get recent sessions for a project.
   */
  async getSessions(projectId: string, limit = 10): Promise<Session[]> {
    const response = await fetch(
      `${this.supabaseUrl}/rest/v1/orchestration_sessions?project_id=eq.${projectId}&order=created_at.desc&limit=${limit}`,
      {
        headers: {
          'apikey': this.supabaseKey,
          'Authorization': `Bearer ${this.supabaseKey}`,
        },
      }
    );
    if (!response.ok) throw new Error(`Failed to fetch sessions: ${response.statusText}`);
    return response.json();
  }

  /**
   * Get cost summary for a project.
   */
  async getCostSummary(projectId: string): Promise<{ total_cost_usd: number; sessions: number }> {
    const sessions = await this.getSessions(projectId, 100);
    const total = sessions.reduce((sum, s) => sum + (s.total_llm_cost_usd || 0), 0);
    return { total_cost_usd: Math.round(total * 10000) / 10000, sessions: sessions.length };
  }
}

export default RuntimeOSClient;
