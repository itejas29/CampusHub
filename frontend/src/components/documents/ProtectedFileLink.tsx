import { useState, type ReactNode } from "react";

import { ApiError, openProtectedFile } from "@/lib/api";

/**
 * A link-styled control that opens a stored file.
 *
 * A file URL is an API route that checks who is asking, so it has to be
 * fetched with the sign-in token. A plain `<a href target="_blank">` sends
 * none: the API answered 401, and in production the relative link reached the
 * frontend host instead of the API (QA Phase E). This opens it the way
 * `openProtectedFile` does everywhere else, and says why if it cannot.
 */
export function ProtectedFileLink({
  url, className, children,
}: { url: string; className?: string; children: ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  return (
    <>
      <button
        type="button" className={className} disabled={busy} aria-busy={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            await openProtectedFile(url);
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Could not open the file.");
          } finally {
            setBusy(false);
          }
        }}
      >
        {children}
      </button>
      {error && <span role="alert" className="ml-1.5 text-2xs text-danger">{error}</span>}
    </>
  );
}
