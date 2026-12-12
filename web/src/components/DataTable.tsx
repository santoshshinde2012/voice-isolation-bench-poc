import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import "./result-views.css";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  minWidth?: number;
  width?: string;
  rowHeader?: boolean;
  sticky?: boolean;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  highlight,
  layout = "scroll",
  label = "Comparison table",
  emptyMessage = "No measurements are available for this table.",
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  highlight?: (row: T) => boolean;
  layout?: "scroll" | "fit";
  label?: string;
  emptyMessage?: string;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const tableRef = useRef<HTMLTableElement>(null);
  const guideId = useId();
  const [overflows, setOverflows] = useState(false);

  useEffect(() => {
    const scroll = scrollRef.current;
    const table = tableRef.current;
    if (!scroll || !table) return;
    const measure = () => setOverflows(scroll.scrollWidth > scroll.clientWidth + 1);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(scroll);
    observer.observe(table);
    return () => observer.disconnect();
  }, [rows.length]);

  if (!rows.length) return <p className="result-empty">{emptyMessage}</p>;
  return (
    <div className="result-table-frame">
      <div ref={scrollRef} className="result-scroll" tabIndex={overflows ? 0 : undefined} role="region"
        aria-label={label} aria-describedby={overflows ? guideId : undefined}>
        <table ref={tableRef} className="result-table" data-layout={layout}>
          <caption className="sr-only">{label}</caption>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} scope="col"
                  style={{ width: column.width, minWidth: column.minWidth }}
                  className={column.align === "right" ? "result-number" : undefined}
                  data-sticky={column.sticky ? true : undefined}>
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={rowKey(row, index)} data-highlight={highlight?.(row) ? true : undefined}>
                {columns.map((column) => {
                  const Cell = column.rowHeader ? "th" : "td";
                  return (
                    <Cell key={column.key} scope={column.rowHeader ? "row" : undefined}
                      className={column.align === "right" ? "result-number" : undefined}
                      data-sticky={column.sticky ? true : undefined}>
                      {column.render(row)}
                    </Cell>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {overflows && <p id={guideId} className="result-table-guide">Scroll horizontally to see more columns.</p>}
    </div>
  );
}
