import type { NotificationResponse } from '../../types/contracts'

/** Where a notification leads, from its type and the ids in its payload. */
export function notificationTarget(n: NotificationResponse): string | null {
  const jobId = typeof n.payload?.job_id === 'number' ? n.payload.job_id : null
  switch (n.notification_type) {
    case 'application_received':
    case 'application_withdrawn':
      return jobId ? `/my-work/postings/${jobId}/applicants` : '/my-work/postings'
    case 'application_shortlisted':
    case 'application_accepted':
    case 'application_rejected':
      return '/my-work'
    case 'job_status':
      return '/my-work/postings'
    case 'job_recommended':
      return jobId ? `/jobs/${jobId}` : null
    default:
      return null
  }
}
