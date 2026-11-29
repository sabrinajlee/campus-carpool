// Shared display formatting, so every page shows dates, times and prices the same way.
// Dates come from the API as ISO strings in UTC; these show them in the user's local time.

// "Fri, Nov 13"
export function formatShortDate(value) {
  return toDate(value)?.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }) ?? "";
}

// "Friday, November 13"
export function formatLongDate(value) {
  return toDate(value)?.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" }) ?? "";
}

// "4:30 PM"
export function formatTime(value) {
  return toDate(value)?.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) ?? "";
}

// 15 -> "$15", 12.5 -> "$12.50"
export function formatPrice(value) {
  const amount = Number(value);
  if (value === null || value === undefined || value === "" || Number.isNaN(amount)) return "";
  return `$${Number.isInteger(amount) ? amount : amount.toFixed(2)}`;
}

// "jane doe" -> "Jane Doe", "mary-kate o'neil" -> "Mary-Kate O'neil".
// Only the first letter of each word (after a space or hyphen) is capitalised; the rest is
// left as typed, so names like "McDonald" stay as they are.
export function formatName(value) {
  if (!value) return "";
  return value.replace(/(^|[\s-])(\p{L})/gu, (_, before, letter) => before + letter.toUpperCase());
}

// "6475550123" -> "(647) 555-0123". The API stores phone numbers as 10 digits.
// Also accepts 11 digits starting with 1 ("16475550123"). Anything else is shown as is.
export function formatPhone(value) {
  if (!value) return "";
  let digits = String(value).replace(/\D/g, "");
  if (digits.length === 11 && digits.startsWith("1")) digits = digits.slice(1);
  if (digits.length !== 10) return String(value);
  return `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`;
}

function toDate(value) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}
