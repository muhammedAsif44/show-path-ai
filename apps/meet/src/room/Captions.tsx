import { usePresenterName } from '@/lib/presenter';

interface Props {
  /** What Maya is saying right now, or the last thing she said. */
  text: string | null;
}

/**
 * Live captions under the stage. The box keeps its height, so the page does not jump
 * when words appear. Screen readers hear new captions politely (they do not interrupt).
 */
export function Captions({ text }: Props) {
  const presenterName = usePresenterName();
  return (
    <div
      data-testid="captions"
      aria-live="polite"
      aria-label="Captions"
      className="flex min-h-16 items-center px-2"
    >
      {text ? (
        <p className="max-w-[62ch] text-lg leading-snug">
          <span className="font-semibold">{presenterName}: </span>
          {text}
        </p>
      ) : (
        <p className="text-muted-foreground">Captions appear here when {presenterName} speaks.</p>
      )}
    </div>
  );
}
