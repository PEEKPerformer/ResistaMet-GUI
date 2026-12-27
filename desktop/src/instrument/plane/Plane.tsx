// The V-I plane: what the instrument may do, what it is asked to do, and where
// it is. One drawing in four sizes. Everything comes in through the props, and
// the props say what was asked and what the instrument has reported: dashed is
// asked or unknown, solid is reported, filled is live.

import { IvFace, type IvProps } from "./IvFace.tsx";
import { LampFace, type LampProps } from "./LampFace.tsx";
import { LargeFace, SmallFace, type LargeProps, type SmallProps } from "./LogFace.tsx";

export type PlaneProps =
  /** The display before a run. */
  | ({ face: "large" } & LargeProps)
  /** The instrument pane during one, with the noise lens. */
  | ({ face: "small" } & SmallProps)
  /** The output lamp in the run bar; takes the colour of its text. */
  | ({ face: "lamp" } & LampProps)
  /** The curve of a sweep, on plain axes. */
  | ({ face: "iv" } & IvProps);

export function Plane(props: PlaneProps) {
  switch (props.face) {
    case "large":
      return <LargeFace {...props} />;
    case "small":
      return <SmallFace {...props} />;
    case "lamp":
      return <LampFace {...props} />;
    case "iv":
      return <IvFace {...props} />;
  }
}

export { ModeIcon, type Movement } from "./ModeIcon.tsx";
