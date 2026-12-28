/** Puts the keyboard in the field of the screen that is open called `name`. */
export function goToField(name: string): void {
  const labels = [...document.querySelectorAll<HTMLLabelElement>("main label")];
  labels.find((label) => (label.firstElementChild ?? label).textContent === name)?.control?.focus();
}
