import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Field, { describedBy } from '../components/Field.jsx';
import GuideView from '../components/GuideView.jsx';
import PageTitle from '../components/PageTitle.jsx';
import WorkDayPicker, { checkWorkDay } from '../components/WorkDayPicker.jsx';
import { addAssignment, knownClasses, previewGuide } from '../api.js';
import { COLORS, DEFAULT_COLOR, colorHex } from '../colors.js';
import { addDays, nextWeekday, todayISO } from '../dates.js';
import { formatHours, readHours } from '../hours.js';
import { useBackLink } from '../navigation.js';

// Required fields can be converted to use validation microservice
const REQUIRED = ['name', 'className', 'due', 'hours', 'workOn'];

const MESSAGES = {
  name: 'Please give it a name.',
  className: 'Please say which class.',
  due: 'Please pick a due date.',
};

// quick buttons next to the hours box (IH#7)
const QUICK_HOURS = [0.5, 1, 2, 4];

/** Common due dates: tomorrow, the coming Monday and a week from today. */
function duePicks(today) {
  return [
    { label: 'Tomorrow', date: addDays(today, 1) },
    { label: 'Monday', date: nextWeekday(today, 1) },
    { label: 'Next week', date: addDays(today, 7) },
  ].filter((p, i, all) => all.findIndex((q) => q.date === p.date) === i);
}

const HINTS = {
  note: 'The note is shown on the assignment’s study guide, so the instructions are right next to your plan.',
};

function validate(form, today) {
  const errors = {};
  for (const field in MESSAGES) {
    if (!form[field].trim()) errors[field] = MESSAGES[field];
  }

  const hoursError = readHours(form.hours).error;
  if (hoursError) errors.hours = hoursError;

  const workOnError = checkWorkDay(form.workOn, form.due, today);
  if (workOnError) errors.workOn = workOnError;

  return errors;
}

export default function AddAssignment() {
  const navigate = useNavigate();
  const onBack = useBackLink();
  const today = todayISO();

  const [form, setForm] = useState(() => ({
    name: '',
    className: '',
    color: DEFAULT_COLOR,
    due: today,
    hours: '',
    workOn: today,
    note: '',
  }));

  const [errors, setErrors] = useState({});
  const [classes, setClasses] = useState([]);
  const [colorPicked, setColorPicked] = useState(false);
  const [workDayPicked, setWorkDayPicked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [guide, setGuide] = useState(null);
  const [building, setBuilding] = useState(false);
  const [guideError, setGuideError] = useState('');

  const fieldRefs = {
    name: useRef(null),
    className: useRef(null),
    due: useRef(null),
    hours: useRef(null),
    workOn: useRef(null),
  };

  useEffect(() => {
    knownClasses().then(setClasses);
  }, []);

  function update(field, value) {
    setForm((f) => {
      const next = { ...f, [field]: value };
      // Reuse the color picked last time for a class, unless the user chose one here.
      if (field === 'className' && !colorPicked) {
        const known = classes.find((c) => c.name.toLowerCase() === value.trim().toLowerCase());
        if (known) next.color = known.color;
      }
      // The work day follows the due date until the user picks one.
      if (field === 'due' && !workDayPicked && value >= today) {
        next.workOn = value;
      }
      return next;
    });

    // clear the error once they start fixing it
    if (errors[field] && value.trim()) {
      setErrors((prev) => {
        const copy = { ...prev };
        delete copy[field];
        return copy;
      });
    }
  }

  /** Has AI write the study guide from what's typed so far. A blank time estimate is filled in from it. */
  async function handleBuildGuide() {
    if (!form.note.trim()) {
      setGuideError('Say what it asks for above first, so there is something to build it from.');
      return;
    }

    setBuilding(true);
    setGuideError('');
    try {
      const built = await previewGuide(form);
      setGuide(built);
      if (!form.hours && built.estimatedHours) {
        update('hours', String(built.estimatedHours));
      }
    }
    catch (err) {
      setGuideError(err.message);
    }
    setBuilding(false);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (saving) return;

    const newErrors = validate(form, today);
    setErrors(newErrors);

    // jump to the first field with a problem
    const firstError = REQUIRED.find((f) => newErrors[f]);
    if (firstError) {
      fieldRefs[firstError].current?.focus();
      return;
    }

    setSaving(true);
    setSaveError('');
    try {
      await addAssignment({ ...form, hours: readHours(form.hours).hours, guide });
    }
    catch (err) {
      // Field problems the server caught go next to their fields; anything else goes by the Save button.
      setErrors(err.fields || {});
      setSaveError(err.message);
      setSaving(false);
      return;
    }

    navigate('/');
  }

  // shared props for each input
  const bind = (field) => ({
    id: field,
    ref: fieldRefs[field],
    value: form[field],
    onChange: (e) => update(field, e.target.value),
    'aria-invalid': Boolean(errors[field]),
    'aria-describedby': describedBy(field, { error: errors[field], hint: HINTS[field] }),
  });

  return (
    <>
      <div className="page-head">
        <div>
          <PageTitle docTitle="New assignment">New assignment</PageTitle>
          <p className="subtitle">
            Four quick questions, plus an optional time estimate and note. About a minute.
            <br />
            The ones with * are required.
          </p>
        </div>
      </div>

      <form className="form" onSubmit={handleSubmit} noValidate>
        <Field id="name" label="What is it?" required error={errors.name}>
          <input className="input" type="text" autoComplete="off" placeholder="e.g. CS 361 Assignment 2" {...bind('name')} />
        </Field>

        <Field
          id="className"
          label="Which class?"
          required
          error={errors.className}
          after={
            <div className="inline" role="radiogroup" aria-labelledby="colors-label">
              <span id="colors-label" className="muted">
                Color for this class:
              </span>
              {COLORS.map((c) => (
                <label key={c.id} className="swatch" title={c.label}>
                  <input
                    type="radio"
                    name="color"
                    value={c.id}
                    checked={form.color === c.id}
                    onChange={() => {
                      setColorPicked(true);
                      update('color', c.id);
                    }}
                    aria-label={c.label}
                  />
                  <span style={{ '--swatch': c.hex }} />
                </label>
              ))}
            </div>
          }
        >
          <input
            className="input"
            type="text"
            autoComplete="off"
            list="known-classes"
            placeholder="e.g. CS 361"
            {...bind('className')}
          />
          <datalist id="known-classes">
            {classes.map((c) => (
              <option key={c.name} value={c.name} />
            ))}
          </datalist>
          {classes.length > 0 && (
            <div className="inline">
              {classes.slice(0, 6).map((c) => (
                <button
                  key={c.name}
                  type="button"
                  className="btn chip"
                  aria-pressed={form.className.trim().toLowerCase() === c.name.toLowerCase()}
                  onClick={() => {
                    update('className', c.name);
                    update('color', c.color);
                  }}
                >
                  <span className="dot" style={{ background: colorHex(c.color) }} aria-hidden="true" />
                  {c.name}
                </button>
              ))}
            </div>
          )}
        </Field>

        <Field id="due" label="When is it due?" required error={errors.due}>
          <div className="inline">
            <input className="input input--short" type="date" {...bind('due')} />
            {duePicks(today).map((p) => (
              <button
                key={p.date}
                type="button"
                className="btn chip"
                aria-pressed={form.due === p.date}
                onClick={() => update('due', p.date)}
              >
                {p.label}
              </button>
            ))}
          </div>
        </Field>

        <Field id="hours" label="About how long will it take?" error={errors.hours}>
          <div className="inline">
            <input
              className="input input--hours"
              type="number"
              inputMode="decimal"
              min="0.25"
              max="100"
              step="0.25"
              {...bind('hours')}
            />
            <span className="muted">hours</span>
            {QUICK_HOURS.map((h) => (
              <button
                key={h}
                type="button"
                className="btn chip"
                aria-pressed={Number(form.hours) === h}
                onClick={() => update('hours', String(h))}
              >
                {formatHours(h)}
              </button>
            ))}
          </div>
        </Field>

        <Field id="workOn" label="When will you work on it?" required error={errors.workOn}>
          <WorkDayPicker
            id="workOn"
            inputRef={fieldRefs.workOn}
            value={form.workOn}
            due={form.due || today}
            today={today}
            onChange={(value) => {
              setWorkDayPicked(true);
              update('workOn', value);
            }}
            invalid={Boolean(errors.workOn)}
            describedBy={bind('workOn')['aria-describedby']}
          />
        </Field>

        <Field id="note" label="What does it ask for?" hint={HINTS.note}>
          <textarea
            className="input"
            rows={4}
            maxLength={20000}
            placeholder="Paste the assignment instructions, or describe areas to study."
            {...bind('note')}
          />
        </Field>

        <div className="field">
          <span className="label">
            Study guide <span className="muted">optional</span>
          </span>
          <p className="lead">
            AI reads what you wrote above, finds videos and materials to study, and estimates how long it will take.
          </p>
          <div className="inline">
            <button type="button" className="btn" onClick={handleBuildGuide} disabled={building}>
              {building ? 'Finding materials…' : guide ? 'Build it again' : 'Build study guide'}
            </button>
            {guide?.estimatedHours && Number(form.hours) !== guide.estimatedHours && (
              <button type="button" className="btn chip" onClick={() => update('hours', String(guide.estimatedHours))}>
                Use AI’s {formatHours(guide.estimatedHours)} as the time estimate
              </button>
            )}
          </div>
          {guideError && <p className="error">Couldn’t build it: {guideError}</p>}
          {guide && (
            <div aria-live="polite">
              <GuideView guide={guide} />
              <p className="hint">Saved with the assignment.</p>
            </div>
          )}
        </div>

        <div className="inline">
          <button type="submit" className="btn btn--solid" disabled={saving}>
            {saving ? 'Saving…' : 'Save'}
          </button>
          <Link to="/" className="link" onClick={onBack}>
            cancel, go back
          </Link>
        </div>
        {saveError && (
          <p className="error" role="alert">
            Couldn’t save: {saveError}
          </p>
        )}
      </form>
    </>
  );
}
