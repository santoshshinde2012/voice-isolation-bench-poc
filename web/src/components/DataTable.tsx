import type { ReactNode } from "react";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  minWidth?: number;
  width?: string;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  highlight,
  layout = "scroll",
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  highlight?: (row: T) => boolean;
  layout?: "scroll" | "fit";
}) {
  const fit = layout === "fit";
  return (
    <div className={fit ? "w-full min-w-0" : "overflow-x-auto"}>
      <table className={`w-full border-separate border-spacing-0 ${fit ? "table-fixed" : ""}`}>
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                style={fit ? { width: column.width } : { minWidth: column.minWidth }}
                className={`type-th border-b border-line bg-surface ${
                  fit ? "whitespace-normal px-2 py-2" : "whitespace-nowrap px-3 py-2"
                } ${column.align === "right" ? "text-right" : "text-left"}`}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={rowKey(row, index)} className={highlight?.(row) ? "bg-[#F5F9FF]" : undefined}>
              {columns.map((column) => (
                <td
                  key={column.key}
                  className={`border-b border-[#EEF2F6] text-[13.5px] leading-snug text-[#334155] ${
                    fit ? "whitespace-normal px-2 py-2 align-top" : "whitespace-nowrap px-3 py-2"
                  } ${column.align === "right" ? "num text-right" : "text-left"}`}
                >
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
