import { Star } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';

interface Props {
  /** Send the rating, then leave. */
  onSubmit: (stars: number, comment: string) => Promise<void>;
  /** Leave without rating. */
  onSkip: () => void;
}

/** "How was it?" shown when the customer presses Leave. Rating is optional: Skip always works. */
export function RatingCard({ onSubmit, onSkip }: Props) {
  const [stars, setStars] = useState(0);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const first = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    first.current?.focus();
  }, []);

  async function send() {
    if (stars === 0 || busy) return;
    setBusy(true);
    await onSubmit(stars, comment.trim());
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/50 p-4"
      onKeyDown={(e) => {
        if (e.key === 'Escape') onSkip();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="rating-title"
        className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl"
      >
        <h2 id="rating-title" className="text-lg font-semibold text-foreground">
          How was your meeting?
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">Your answer helps us make it better.</p>
        <div role="radiogroup" aria-label="Your rating" className="mt-4 flex gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              ref={n === 1 ? first : undefined}
              type="button"
              role="radio"
              aria-checked={stars === n}
              aria-label={n === 1 ? '1 star' : `${n} stars`}
              onClick={() => setStars(n)}
              className="flex size-11 items-center justify-center rounded-lg outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              <Star
                aria-hidden="true"
                className={`size-7 ${n <= stars ? 'fill-[#FF6B4A] text-[#FF6B4A]' : 'text-muted-foreground'}`}
              />
            </button>
          ))}
        </div>
        <label htmlFor="rating-comment" className="mt-4 block text-sm font-medium">
          Anything to add? (optional)
        </label>
        <textarea
          id="rating-comment"
          value={comment}
          maxLength={500}
          rows={3}
          onChange={(e) => setComment(e.target.value)}
          className="mt-1 w-full rounded-md border border-input p-2 text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        />
        <p className="mt-1 text-xs text-muted-foreground">
          Please do not write phone numbers or emails.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="outline" onClick={onSkip} disabled={busy}>
            Skip
          </Button>
          <Button onClick={() => void send()} disabled={stars === 0 || busy}>
            Send and leave
          </Button>
        </div>
      </div>
    </div>
  );
}
