// Rows of figures. With `onSelect` a row can be chosen: anywhere with the
// mouse, by the button in its first cell with the keyboard.

import type { ReactNode } from "react";
import styles from "./Table.module.css";

export interface Column<Row> {
  id: string;
  head: string;
  cell: (row: Row) => ReactNode;
  /** Text stands left, figures right. */
  text?: boolean | undefined;
  /** Sentences: they wrap, where figures do not. */
  long?: boolean | undefined;
  /** Left out in the smallest window. */
  minor?: boolean | undefined;
}

export interface TableProps<Row> {
  /** What the table is, for screen readers. */
  label: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  rowKey: (row: Row) => string;
  selected?: string | undefined;
  onSelect?: ((row: Row) => void) | undefined;
  /** Kept, but not counted: struck out and dimmed. */
  excluded?: ((row: Row) => boolean) | undefined;
  /** Shown instead of rows when there are none. */
  empty?: string | undefined;
}

export function Table<Row>({ label, columns, rows, rowKey, selected, onSelect, excluded, empty }: TableProps<Row>) {
  return (
    <table className={styles.table} aria-label={label} data-selectable={onSelect !== undefined}>
      <thead>
        <tr>
          {columns.map((column) => (
            <th key={column.id} scope="col" data-text={column.text} data-minor={column.minor}>
              {column.head}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 && empty ? (
          <tr>
            <td data-text="true" colSpan={columns.length}>
              {empty}
            </td>
          </tr>
        ) : null}
        {rows.map((row) => {
          const key = rowKey(row);
          return (
            <tr
              key={key}
              data-selected={key === selected}
              data-excluded={excluded?.(row) ?? false}
              onClick={onSelect ? () => onSelect(row) : undefined}
            >
              {columns.map((column, at) => (
                <td key={column.id} data-text={column.text} data-long={column.long} data-minor={column.minor}>
                  {onSelect && at === 0 ? (
                    <button type="button" aria-pressed={key === selected}>
                      {column.cell(row)}
                    </button>
                  ) : (
                    column.cell(row)
                  )}
                </td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
