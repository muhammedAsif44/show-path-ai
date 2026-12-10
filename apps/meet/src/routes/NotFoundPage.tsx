/** Shown for "/" and for any address we do not know. Customers always arrive through an invite link. */
export function NotFoundPage() {
  return (
    <main className="mx-auto grid min-h-dvh max-w-md place-items-center px-6 text-center">
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">Open your invite link</h1>
        <p className="text-muted-foreground">
          Meetings start from the invite link in your email. Click that link to join. If it does not
          work, ask the person who invited you for a new one.
        </p>
      </div>
    </main>
  );
}
