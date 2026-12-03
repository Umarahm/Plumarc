// Only these fixed messages are shown; text from a URL or a server is never displayed.
export const ERROR_MESSAGES = {
  name_taken: "An organization with that name already exists",
  already_member: "That person already belongs to an organization",
  own_membership: "You cannot change or remove your own membership",
  own_upload: "Another admin has to review a file you uploaded",
  not_pending: "This version is no longer waiting for review",
  not_waiting: "This file is no longer being processed",
  flagged: "Tick the box to confirm you read the findings",
  wrong_state: "That version has changed. Check the list and try again",
  action_expired: "This is no longer waiting. Ask again",
  overlapping_leave: "You already have a leave request for some of those days",
  insufficient_balance: "You do not have enough annual leave for those days",
  bad_dates: "Those dates have no working days, or have passed",
  not_a_manager: "Choose another person whose role is Manager",
  blocked: "Blocked: this looks like an attempt to override the assistant's rules. Reword it",
  duplicate_file: "This file was already added to the document",
  try_again: "Someone else changed this document. Try again",
  unsupported_file: "Use a PDF, Word (.docx), text or Markdown file with content",
  file_too_large: "The file is larger than 10 MB",
  invalid: "Check the values. A user ID looks like auth0|abc123",
  not_found: "That item no longer exists",
  forbidden: "You are not allowed to do that",
  expired: "Your session ended. Reload the page and sign in again",
  unavailable: "The change could not be confirmed. Check the list before trying again",
} as const;

export type ErrorCode = keyof typeof ERROR_MESSAGES;

export function errorMessage(code: unknown): string | null {
  if (code === undefined) return null;
  return typeof code === "string" && Object.hasOwn(ERROR_MESSAGES, code)
    ? ERROR_MESSAGES[code as ErrorCode]
    : ERROR_MESSAGES.unavailable;
}
