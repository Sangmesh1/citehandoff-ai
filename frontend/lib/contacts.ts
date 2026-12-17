// Keep separator handling in sync with backend/app/contacts.py. Treat Unicode
// spaces and dashes as ordinary separators only inside a phone number.
const contact = /[^\s@<>]+@[^\s@<>]+|(?<![\p{L}\p{N}_])[+(]?\p{Nd}(?:[\p{White_Space}\u200b\u2060\ufeff\u2010-\u2015\u2212().-]*\p{Nd}){6,}(?![\p{L}\p{N}_])/gu;

export function redactContacts(text: string) {
  return text.replace(contact, "[contact removed]");
}
