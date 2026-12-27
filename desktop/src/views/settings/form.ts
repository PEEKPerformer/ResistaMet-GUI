// The profile every section of Settings edits, and how a section changes it.

import { createContext, useContext, useMemo } from "react";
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
