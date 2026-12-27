// A key: the one kind of button. "primary" starts something, "hazard" turns on
// a dangerous voltage, "stop" is Stop. One that turns the output on is a
// LiveKey.

import type { ButtonHTMLAttributes, Ref } from "react";
import styles from "./Key.module.css";

export interface KeyProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className" | "style"> {
  kind?: "plain" | "primary" | "hazard" | "stop" | undefined;
  size?: "small" | "normal" | "large" | undefined;
  ref?: Ref<HTMLButtonElement> | undefined;
}

export function Key({ kind = "plain", size = "normal", type = "button", ...rest }: KeyProps) {
  return <button type={type} className={styles.key} data-kind={kind} data-size={size} {...rest} />;
}
