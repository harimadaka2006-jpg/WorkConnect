/**
 * Change this together with NOTICE_VERSION in the backend's
 * training_data_service.py whenever the notice changes in meaning.
 * People who said yes to the older text are then asked again.
 */
export const NOTICE_VERSION = '2026-12'

/** Where people can ask about their information; the line is hidden while empty. */
export const CONTACT_EMAIL: string = import.meta.env.VITE_CONTACT_EMAIL?.trim() ?? ''
