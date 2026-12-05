import { useEffect, useState } from 'react';
import { getQuote } from '../api.js';

export default function Quote({ tag }) {
  const [quote, setQuote] = useState(null);

  useEffect(() => {
    let live = true;
    getQuote(tag).then((found) => {
      if (live) {
        setQuote(found);
      }
    });

    return () => {
      live = false;
    };
  }, []);

  if (!quote) {
    return null;
  }

  return (
    <figure className="quote">
      <blockquote>“{quote.quote}”</blockquote>
      <figcaption className="muted">— {quote.author}</figcaption>
    </figure>
  );
}
