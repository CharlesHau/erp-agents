import {
  DataGrid,
  DataGridBody,
  DataGridCell,
  DataGridHeader,
  DataGridHeaderCell,
  DataGridRow,
  createTableColumn,
  makeStyles,
  mergeClasses,
  tokens,
  type TableColumnDefinition,
} from "@fluentui/react-components";
import { useMemo, type KeyboardEvent, type ReactNode } from "react";
import { compareCells, formatCell, isRightAligned, type CellValue, type ColumnType } from "../lib/format";

export interface ColumnDef<T> {
  id: string;
  header: string;
  /** Type de la colonne : pilote le format, l'alignement et le tri. */
  type?: ColumnType;
  accessor: (row: T) => CellValue;
  /** Nombre de décimales pour `amount` et `rate` (défaut : 2 et 10). */
  decimals?: number;
  /** Largeur par défaut en pixels. */
  width?: number;
  sortable?: boolean;
  /** Remplace le rendu de la cellule (éditeur de ligne, badge…) ; le texte formaté reste le défaut. */
  renderCell?: (row: T, formatted: string) => ReactNode;
}

const useStyles = makeStyles({
  grid: { width: "100%" },
  right: { justifyContent: "flex-end", textAlign: "right", fontVariantNumeric: "tabular-nums" },
  mono: { fontFamily: tokens.fontFamilyMonospace },
  row: { cursor: "pointer" },
  empty: { padding: "24px 16px", color: tokens.colorNeutralForeground3 },
});

export interface DataTableProps<T> {
  columns: ColumnDef<T>[];
  rows: T[];
  getRowId: (row: T) => string;
  onRowClick?: (row: T) => void;
  emptyText?: string;
  ariaLabel: string;
  /** Tri par clic sur l'en-tête (défaut : oui). À désactiver pour une grille de saisie. */
  sortable?: boolean;
  /** Navigation clavier : `none` laisse Tab parcourir les éditeurs d'une grille de saisie (défaut : `cell`). */
  focusMode?: "none" | "cell";
}

/** Grille dense typée (montants à droite, dates JJ/MM/AAAA, tri sans flottant). Réutilisable seule. */
export function DataTable<T>({ columns, rows, getRowId, onRowClick, emptyText, ariaLabel, sortable = true, focusMode }: DataTableProps<T>) {
  const styles = useStyles();
  const defs = useMemo<TableColumnDefinition<T>[]>(
    () =>
      columns.map((c) =>
        createTableColumn<T>({
          columnId: c.id,
          compare: (a, b) => compareCells(c.accessor(a), c.accessor(b), c.type),
          renderHeaderCell: () => (isRightAligned(c.type) ? <span style={{ display: "block", width: "100%", textAlign: "right" }}>{c.header}</span> : c.header),
          renderCell: (row) => {
            const formatted = formatCell(c.accessor(row), c.type, { decimals: c.decimals });
            const content = c.renderCell ? c.renderCell(row, formatted) : formatted;
            return <span className={mergeClasses(c.type === "code" && styles.mono)}>{content}</span>;
          },
        }),
      ),
    [columns, styles.mono],
  );
  const columnSizing = useMemo(
    () => Object.fromEntries(columns.map((c) => [c.id, { defaultWidth: c.width ?? 160, minWidth: 60 }])),
    [columns],
  );
  return (
    <>
      <DataGrid
        className={styles.grid}
        items={rows}
        columns={defs}
        getRowId={getRowId}
        sortable={sortable}
        {...(focusMode ? { focusMode } : {})}
        size="small"
        resizableColumns
        columnSizingOptions={columnSizing}
        aria-label={ariaLabel}
      >
        <DataGridHeader>
          <DataGridRow>
            {({ renderHeaderCell, columnId }) => {
              const col = columns.find((c) => c.id === columnId);
              return (
                <DataGridHeaderCell
                  className={isRightAligned(col?.type) ? styles.right : undefined}
                  {...(col?.sortable === false || !sortable ? { sortable: false } : {})}
                >
                  {renderHeaderCell()}
                </DataGridHeaderCell>
              );
            }}
          </DataGridRow>
        </DataGridHeader>
        <DataGridBody<T>>
          {({ item, rowId }) => (
            <DataGridRow<T>
              key={rowId}
              className={onRowClick ? styles.row : undefined}
              onClick={onRowClick ? () => onRowClick(item) : undefined}
              onKeyDown={onRowClick ? (e: KeyboardEvent<HTMLDivElement>) => e.key === "Enter" && onRowClick(item) : undefined}
            >
              {({ renderCell, columnId }) => {
                const col = columns.find((c) => c.id === columnId);
                return (
                  <DataGridCell className={isRightAligned(col?.type) ? styles.right : undefined}>{renderCell(item)}</DataGridCell>
                );
              }}
            </DataGridRow>
          )}
        </DataGridBody>
      </DataGrid>
      {rows.length === 0 ? <div className={styles.empty}>{emptyText ?? "Aucun enregistrement."}</div> : null}
    </>
  );
}
