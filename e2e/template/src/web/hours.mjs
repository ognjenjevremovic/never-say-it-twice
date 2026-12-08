// The hour a timestamp falls in, as the opening-hours line shows it.
export function hourOf(timestamp) {
  const hour = new Date(timestamp).getHours();
  return `${String(hour).padStart(2, "0")}:00`;
}
