"use client";

import { useState } from "react";
import {
  ColumnDef, flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel, getSortedRowModel,
  SortingState, useReactTable, VisibilityState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Columns3, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData, TValue> {
    label?: string;
    className?: string;
  }
}

/** The dashboard-01 table: toolbar, column menu, sticky muted header and rows-per-page footer. */
export function DataTable<T>({
  columns, data, noun, search, toolbar, initialSort = [],
}: {
  columns: ColumnDef<T>[];
  data: T[];
  noun: string;
  search?: (row: T) => string;
  toolbar?: React.ReactNode;
  initialSort?: SortingState;
}) {
  const [sorting, setSorting] = useState<SortingState>(initialSort);
  const [visibility, setVisibility] = useState<VisibilityState>({});
  const [query, setQuery] = useState("");
  const table = useReactTable({
    data,
    columns,
    state: { sorting, columnVisibility: visibility, globalFilter: query },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setVisibility,
    onGlobalFilterChange: setQuery,
    globalFilterFn: (row, _column, value: string) => (search?.(row.original) ?? "").toLowerCase().includes(value.toLowerCase()),
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 10 } },
  });
  const matched = table.getFilteredRowModel().rows.length;
  const { pageIndex, pageSize } = table.getState().pagination;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        {search ? (
          <label className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-muted-foreground" aria-hidden="true" />
            <Input
              value={query}
              onChange={(event) => { setQuery(event.target.value); table.setPageIndex(0); }}
              placeholder={`Search ${noun}`}
              aria-label={`Search ${noun}`}
              className="bg-card pl-8"
            />
          </label>
        ) : null}
        {toolbar}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="ml-auto h-9"><Columns3 aria-hidden="true" /> Columns</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            {table.getAllColumns().filter((column) => column.getCanHide()).map((column) => (
              <DropdownMenuCheckboxItem key={column.id} checked={column.getIsVisible()} onCheckedChange={(value) => column.toggleVisibility(!!value)}>
                {column.columnDef.meta?.label ?? column.id}
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <div className="overflow-hidden rounded-lg border bg-card">
        <Table>
          <TableHeader className="bg-muted/70">
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id}>
                {group.headers.map((header) => {
                  const sorted = header.column.getIsSorted();
                  const Icon = sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ArrowUpDown;
                  const content = flexRender(header.column.columnDef.header, header.getContext());
                  return (
                    <TableHead
                      key={header.id}
                      className={`px-4 ${header.column.columnDef.meta?.className ?? ""}`}
                      aria-sort={header.column.getCanSort() ? (sorted ? (sorted === "asc" ? "ascending" : "descending") : "none") : undefined}
                    >
                      {header.column.getCanSort() ? (
                        <button type="button" onClick={header.column.getToggleSortingHandler()} className="inline-flex items-center gap-1 font-medium">
                          {content}
                          <Icon className={`size-3.5 ${sorted ? "text-brand" : "opacity-40"}`} aria-hidden="true" />
                        </button>
                      ) : content}
                    </TableHead>
                  );
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.map((row) => (
              <TableRow key={row.id}>
                {row.getVisibleCells().map((cell) => (
                  <TableCell key={cell.id} className={`px-4 py-2.5 ${cell.column.columnDef.meta?.className ?? ""}`}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </TableCell>
                ))}
              </TableRow>
            ))}
            {!matched ? (
              <TableRow>
                <TableCell colSpan={columns.length} className="h-24 text-center text-muted-foreground">No {noun} match.</TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <span className="text-muted-foreground">
          {matched ? `${pageIndex * pageSize + 1}–${Math.min(matched, (pageIndex + 1) * pageSize)} of ${matched} ${noun}` : `0 ${noun}`}
        </span>
        <div className="flex items-center gap-4">
          <div className="hidden items-center gap-2 sm:flex">
            <span className="font-medium">Rows per page</span>
            <Select value={String(pageSize)} onValueChange={(value) => table.setPageSize(Number(value))}>
              <SelectTrigger size="sm" className="w-20 bg-card" aria-label="Rows per page"><SelectValue /></SelectTrigger>
              <SelectContent side="top">
                {[10, 20, 50].map((size) => <SelectItem key={size} value={String(size)}>{size}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div className="flex gap-1.5">
            {([
              ["First page", ChevronsLeft, () => table.setPageIndex(0), table.getCanPreviousPage()],
              ["Previous page", ChevronLeft, () => table.previousPage(), table.getCanPreviousPage()],
              ["Next page", ChevronRight, () => table.nextPage(), table.getCanNextPage()],
              ["Last page", ChevronsRight, () => table.setPageIndex(table.getPageCount() - 1), table.getCanNextPage()],
            ] as const).map(([label, Icon, go, enabled]) => (
              <Button key={label} variant="outline" size="icon" className="size-8 bg-card" aria-label={label} onClick={go} disabled={!enabled}>
                <Icon />
              </Button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
