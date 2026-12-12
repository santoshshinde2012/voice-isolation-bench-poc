import type { ReactNode } from "react";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  minWidth?: number;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  highlight,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  highlight?: (row: T) => boolean;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-[13px]">
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                style={{ minWidth: column.minWidth }}
                className={`whitespace-nowrap border-b border-line bg-surface px-3 py-2 font-semibold text-[#334155] ${
                  column.align === "right" ? "num text-right" : "text-left"
                }`}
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
                  className={`whitespace-nowrap border-b border-[#EEF2F6] px-3 py-2 text-[#1E293B] ${
                    column.align === "right" ? "num text-right" : "text-left"
                  }`}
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
