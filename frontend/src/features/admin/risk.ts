import type { JobResponse, Screening } from '../../types/contracts'

export const RULE_SCORE_MAX = 13

/**
 * The last screening stored on the job (risk_reason is JSON written by the
 * backend). Returns null when the job was never screened or the text is not
 * in the expected shape.
 */
export function storedScreening(job: Pick<JobResponse, 'risk_reason' | 'risk_score'>): Screening | null {
  if (!job.risk_reason) return null
  try {
    const parsed = JSON.parse(job.risk_reason) as Partial<Screening>
    if (typeof parsed.rule_score !== 'number' || !Array.isArray(parsed.flags)) return null
    const priority = parsed.review_priority
    return {
      review_priority: priority === 'review' || priority === 'high_review' ? priority : 'no_flag',
      rule_score: Math.max(0, Math.min(RULE_SCORE_MAX, Math.round(parsed.rule_score))),
      flags: parsed.flags.filter(f => f && typeof f.code === 'string' && typeof f.weight === 'number'),
    }
  } catch {
    return null
  }
}
