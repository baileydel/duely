import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import PageTitle from '../components/PageTitle.jsx';
import AssignmentRow from '../components/AssignmentRow.jsx';
import DoneList from '../components/DoneList.jsx';
import EmptyState from '../components/EmptyState.jsx';
import ExportLinks from '../components/ExportLinks.jsx';
import Quote from '../components/Quote.jsx';
import TodayList from '../components/TodayList.jsx';
import { listAssignments, setChecked, setDone } from '../api.js';
import { daysFromToday, todayISO } from '../dates.js';

const SHOW_DONE_KEY = 'duely.showDone';

const GROUPS = [
  { key: 'overdue', label: 'Overdue', test: (d) => d < 0 },
  { key: 'week', label: 'This week', test: (d) => d >= 0 && d <= 7 },
  { key: 'later', label: 'Later', test: (d) => d > 7 },
];

/** A remembered show/hide choice. Defaults to shown. */
function readShown(key) {
  try {
    return localStorage.getItem(key) !== 'false';
  }
  catch {
    return true;
  }
}

function saveShown(key, shown) {
  try {
    localStorage.setItem(key, String(shown));
  }
  catch {
    /* preference just won't persist */
  }
}

/** The kind of quote that fits what's on the list right now. */
function quoteTag(list, today) {
  const left = list.filter((a) => !a.done && !a.checked);
  if (list.length === 0) {
    return 'planning';
  }
  if (left.length === 0) {
    return 'rest';
  }
  if (left.some((a) => a.due < today)) {
    return 'perseverance';
  }
  if (left.some((a) => a.workOn <= today)) {
    return 'focus';
  }
  return 'motivation';
}

export default function Home() {
  const [items, setItems] = useState(null);
  const [focusId, setFocusId] = useState(null);
  const [showDone, setShowDone] = useState(() => readShown(SHOW_DONE_KEY));

  const today = todayISO();

  useEffect(() => {
    listAssignments().then(setItems);
  }, []);

  const { groups, done, upcoming } = useMemo(() => {
    // The server sends the list soonest first, so the order is kept as it is.
    const list = items ?? [];
    const upcoming = list.filter((a) => !a.done).map((a) => ({ ...a, days: daysFromToday(a.due, today) }));

    return {
      upcoming,
      // Anything listed under Today is left out of the groups below it.
      groups: GROUPS.map((g) => ({
        ...g,
        items: upcoming.filter((a) => g.test(a.days) && !(a.workOn <= today && a.due >= today)),
      })).filter((g) => g.items.length > 0),
      done: list.filter((a) => a.done).sort((a, b) => b.doneAt - a.doneAt),
    };
  }, [items, today]);

  /** Toggles the green check. The row stays where it is until you hide it. */
  async function handleCheck(item) {
    await setChecked(item.id, !item.checked);
    setItems(await listAssignments());
  }

  /** Takes a checked row off the list. It's kept under Done, where undo brings it back. */
  async function handleHide(item) {
    await setDone(item.id, true);
    setItems(await listAssignments());
  }

  async function handleUndo(id) {
    await setDone(id, false);
    setItems(await listAssignments());
    setFocusId(id);
  }

  function toggleDone() {
    setShowDone((open) => {
      saveShown(SHOW_DONE_KEY, !open);
      return !open;
    });
  }

  if (items === null) {
    return null;
  }

  const isEmpty = items.length === 0;
  const upcomingCount = upcoming.length;

  const renderGroup = (g) => (
    <section key={g.key} className={`group group--${g.key}`} aria-labelledby={`group-${g.key}`}>
      <h2 id={`group-${g.key}`} className="title">
        {g.label}
      </h2>
      <ul className="list">
        {g.items.map((a) => (
          <AssignmentRow
            key={a.id}
            item={a}
            today={today}
            onCheck={handleCheck}
            onHide={handleHide}
            focusMe={a.id === focusId}
          />
        ))}
      </ul>
    </section>
  );

  return (
    <>
      <div className="page-head spread">
        <div>
          <PageTitle docTitle="Due soon">Due soon</PageTitle>
        </div>
        {!isEmpty && (
          <Link to="/add" className="btn">
            + Add one
          </Link>
        )}
      </div>

      <Quote tag={quoteTag(items, today)} />

      {isEmpty ? (
        <EmptyState />
      ) : (
        <>
          {groups.filter((g) => g.key === 'overdue').map(renderGroup)}

          {upcomingCount > 0 && <TodayList items={upcoming} today={today} onCheck={handleCheck} onHide={handleHide} />}

          {groups.filter((g) => g.key !== 'overdue').map(renderGroup)}

          {upcomingCount === 0 && <p className="muted line">All caught up. New assignments will show up here.</p>}

          <DoneList items={done} open={showDone} onToggle={toggleDone} onUndo={handleUndo} />

          <ExportLinks />
        </>
      )}
    </>
  );
}
