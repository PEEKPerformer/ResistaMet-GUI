// The profile every section of Settings edits, and how a section changes it.

import { createContext, useContext, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { change, dropEdits, store, useProfileForm, valueIn, type Change, type FormState } from "../../state/profileForm";

export interface Form {
  state: FormState;
  valueOf: (section: string, key: string) => unknown;
  set: (changes: readonly Change[]) => void;
  retry: () => void;
  drop: () => void;
}

export const FormContext = createContext<Form | null>(null);

export function useForm(): Form {
  const form = useContext(FormContext);
  if (!form) throw new Error("useForm outside Settings");
  return form;
}

export function useNewForm(username: string): Form {
  const api = useApi();
  const state = useProfileForm(api, username);
  return useMemo(
    () => ({
      state,
      valueOf: (section, key) => valueIn(state, section, key),
      set: (changes) => void change(api, username, changes),
      retry: () => void store(api, username),
      drop: () => dropEdits(username),
    }),
    [api, username, state],
  );
}

const kept = new Map<string, unknown>();

/** State that outlives the view: what was typed and not yet used is still
 *  there after a look at a measurement. */
export function useKept<T>(name: string, first: T): [T, (next: T) => void] {
  const [value, setValue] = useState<T>(() => (kept.has(name) ? (kept.get(name) as T) : first));
  const keep = (next: T) => {
    kept.set(name, next);
    setValue(next);
  };
  return [value, keep];
}
