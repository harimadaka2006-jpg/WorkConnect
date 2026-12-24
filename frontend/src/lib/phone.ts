/** Mirrors backend/app/schemas/phone.py: 10 digits starting 6-9, with or without +91. */
export const isIndianMobile = (value: string): boolean => /^(\+?91)?[6-9][0-9]{9}$/.test(value.replace(/[\s()-]/g, ''))
