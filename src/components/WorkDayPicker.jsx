/** Returns an error message for a planned day, or ''. */
export function checkWorkDay(workOn, due, today) {
  if (!workOn) {
    return 'Please pick a day to work on it.';
  }
  if (workOn < today) {
    return 'Pick today or a later day.';
  }
  if (due && workOn > due) {
    return 'Pick a day on or before the due date.';
  }
  return '';
}

export default function WorkDayPicker({ id, value, due, today, onChange, inputRef, invalid, describedBy }) {
  return (
    <input
      ref={inputRef}
      id={id}
      className="input input--short"
      type="date"
      min={today}
      max={due}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      aria-invalid={invalid}
      aria-describedby={describedBy}
    />
  );
}
