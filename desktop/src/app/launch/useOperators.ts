// Who has a profile here, read when it is asked who is measuring, and again
// after something may have brought more of them.

import { useEffect, useState } from "react";
import { reasonText } from "../../lib/apiError";
import { useProfileRevision } from "../../state/profileRevision";
import { useApi } from "../AppContext";

export interface Operators {
  users: string[];
  last: string | null;
  /** Why they could not be read. */
  error: string | null;
}

/** Null until they are read, and while nobody asks. */
export function useOperators(asked: boolean): Operators | null {
  const api = useApi();
  const revision = useProfileRevision();
  const [operators, setOperators] = useState<Operators | null>(null);
  useEffect(() => {
    if (!asked) return setOperators(null);
    let stale = false;
    api.users().then(
      ({ users, last_user: last }) => stale || setOperators({ users, last, error: null }),
      (reason: unknown) => stale || setOperators({ users: [], last: null, error: reasonText(reason) }),
    );
    return () => {
      stale = true;
    };
  }, [api, asked, revision]);
  return operators;
}
