// The slot for a drawing of the instrument: the plane, the circuit, a plot.
// It fills its place in the layout and hands the drawing its size in CSS
// pixels, again whenever that changes. The drawing is one SVG of that size,
// with its own accessible name.

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import styles from "./Drawing.module.css";

export interface Size {
  width: number;
  height: number;
}

export type Draw = (size: Size) => ReactNode;

export function Drawing({ draw }: { draw: Draw }) {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<Size | null>(null);
  useLayoutEffect(() => {
    const box = ref.current!;
    const measure = () => {
      const { clientWidth: width, clientHeight: height } = box;
      setSize((last) => (last?.width === width && last.height === height ? last : { width, height }));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} className={styles.box}>
      <div className={styles.drawing}>{size && size.width > 0 && size.height > 0 ? draw(size) : null}</div>
    </div>
  );
}
