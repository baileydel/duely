// Assignment storage. Talks to the Flask + SQLite backend in server/app.py.

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    });
  }
  catch {
    throw new Error('Can’t reach the duely server. Is it running?');
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(body?.error || `The server answered ${response.status}.`);
    error.status = response.status;
    error.fields = body?.fields || {};
    throw error;
  }
  return body;
}

export async function listAssignments() {
  return request('/assignments');
}

export async function getAssignment(id) {
  try {
    return await request(`/assignments/${encodeURIComponent(id)}`);
  }
  catch (err) {
    if (err.status === 404) {
      return null;
    }
    throw err;
  }
}

export async function addAssignment({ name, className, color, due, hours, workOn, note, guide }) {
  return request('/assignments', {
    method: 'POST',
    body: JSON.stringify({ name, className, color, due, hours, workOn, note, guide }),
  });
}

export async function setDone(id, done) {
  return request(`/assignments/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ done }),
  });
}

/** A check mark on a row. Checked rows stay where they are until hidden. */
export async function setChecked(id, checked) {
  return request(`/assignments/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ checked }),
  });
}

export async function knownClasses() {
  return request('/classes');
}

export async function getQuote(tag) {
  try {
    return await request(`/quote?tag=${encodeURIComponent(tag)}`);
  }
  catch {
    return null;
  }
}

export async function exportAssignments(format) {
  let response;
  try {
    response = await fetch(`/api/export?format=${encodeURIComponent(format)}`);
  }
  catch {
    throw new Error('Can’t reach the duely server. Is it running?');
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.error || `The server answered ${response.status}.`);
  }
  return response.blob();
}

/** A study guide for an assignment that isn't saved yet. */
export async function previewGuide({ name, className, due, note }) {
  return request('/guide', {
    method: 'POST',
    body: JSON.stringify({ name, className, due, note }),
  });
}

export async function createGuide(id) {
  return request(`/assignments/${encodeURIComponent(id)}/guide`, { method: 'POST' });
}
