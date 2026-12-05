import { useState } from 'react';
import { exportAssignments } from '../api.js';

const FORMATS = [
  { id: 'csv', label: 'CSV', hint: 'opens in Excel or Sheets' },
  { id: 'json', label: 'JSON', hint: 'for a backup' },
];

function saveFile(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function ExportLinks() {
  const [error, setError] = useState('');

  async function handleExport(format) {
    setError('');
    try {
      saveFile(await exportAssignments(format), `duely-assignments.${format}`);
    }
    catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="export" aria-labelledby="export-heading">
      <h2 id="export-heading" className="label muted">
        Save a copy
      </h2>
      <p className="muted">
        Download every assignment, done ones included:{' '}
        {FORMATS.map((f, i) => (
          <span key={f.id}>
            {i > 0 && ' or '}
            <button type="button" className="link" onClick={() => handleExport(f.id)}>
              {f.label}
            </button>{' '}
            ({f.hint})
          </span>
        ))}
        .
      </p>
      {error && (
        <p className="error" role="alert">
          Couldn’t export: {error}
        </p>
      )}
    </section>
  );
}
