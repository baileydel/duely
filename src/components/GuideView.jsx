import { formatHours } from '../hours.js';

export default function GuideView({ guide }) {
  return (
    <div className="guide">
      <p>{guide.summary}</p>
      {guide.estimatedHours && (
        <p>
          Time estimate: <span className="hours">about {formatHours(guide.estimatedHours)}</span>
        </p>
      )}

      {guide.steps.length > 0 && (
        <>
          <h3>Steps</h3>
          <ol>
            {guide.steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        </>
      )}

      {guide.resources.length > 0 && (
        <>
          <h3>Study materials</h3>
          <ul className="materials">
            {guide.resources.map((r, i) => (
              <li key={i}>
                <span className="kind">{r.type}</span>
                {r.url ? (
                  <a href={r.url} target="_blank" rel="noreferrer">
                    {r.title}
                  </a>
                ) : (
                  r.title
                )}
                {r.why && <span className="muted"> · {r.why}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
