// The film's size, entered once (lib/map/sampleSize.ts).

import { reshaped, type SampleSize, type Shape } from "../../lib/map/sampleSize";
import { NumberField, Select } from "../../ui";

const SHAPES: readonly { value: Shape; label: string }[] = [
  { value: "endless", label: "No size" },
  { value: "circle", label: "Circle" },
  { value: "square", label: "Square" },
  { value: "rectangle", label: "Rectangle" },
];

export function SizeFields({ size, onSize, invalid }: { size: SampleSize; onSize: (size: SampleSize) => void; invalid: boolean }) {
  const length = (label: string, value: number | null, next: (value: number | null) => SampleSize) => (
    <NumberField label={label} unit="mm" value={value} min={0.01} max={1000} nullable figures={5} digits={4} invalid={invalid && value === null} onChange={(v) => onSize(next(v))} />
  );
  return (
    <>
      <Select label="Film" options={SHAPES} value={size.shape} onChange={(shape) => onSize(reshaped(size, shape as Shape))} figures={11} />
      {size.shape === "circle" ? length("Diameter", size.diameter, (diameter) => ({ shape: "circle", diameter })) : null}
      {size.shape === "square" ? length("Side", size.side, (side) => ({ shape: "square", side })) : null}
      {size.shape === "rectangle" ? (
        <>
          {/* As the drawing has them: the array at 0° lies along the length. */}
          {length("Length, along probe", size.length, (value) => ({ shape: "rectangle", length: value, width: size.width }))}
          {length("Width", size.width, (value) => ({ shape: "rectangle", length: size.length, width: value }))}
        </>
      ) : null}
    </>
  );
}
