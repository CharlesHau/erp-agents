import { Input, Spinner, makeStyles, tokens } from "@fluentui/react-components";
import { AddRegular, ArrowClockwiseRegular, SearchRegular } from "@fluentui/react-icons";
import { useMemo, useState, type ReactNode } from "react";
import { formatCell } from "../lib/format";
import { ActionBar, type ActionDef } from "./ActionBar";
import { ApiErrorBar } from "./ApiErrorBar";
import { DataTable, type ColumnDef } from "./DataTable";
import { PageHeader } from "./PageHeader";

const useStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "flex", flexDirection: "column", gap: "8px", flexGrow: 1 },
  filters: { display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "12px" },
  count: { color: tokens.colorNeutralForeground3, marginLeft: "auto", fontSize: tokens.fontSizeBase200 },
  gridWrap: { overflowX: "auto", backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
});

export interface ListPageProps<T> {
  title: string;
  subtitle?: ReactNode;
  columns: ColumnDef<T>[];
  rows: T[] | undefined;
  loading?: boolean;
  /** Erreur de chargement ou d'action (ApiError…), affichée dans la barre d'erreurs. */
  error?: unknown;
  getRowId: (row: T) => string;
  /** Clic (ou Entrée) sur une ligne : ouvre la page détail. */
  onRowClick?: (row: T) => void;
  onNew?: () => void;
  newLabel?: string;
  onRefresh?: () => void;
  /** Actions supplémentaires du volet d'actions (Modifier, Exporter…). */
  actions?: ActionDef[];
  /** Filtres propres à l'écran (listes déroulantes, dates), à gauche du filtre rapide. */
  filters?: ReactNode;
  /** Contenu libre sous la grille (outils, totaux). */
  footer?: ReactNode;
  filterPlaceholder?: string;
  emptyText?: string;
  /** Rendu de remplacement du corps (ex. invitation à choisir un filtre obligatoire). */
  notice?: ReactNode;
}

/** Modèle de page liste : volet d'actions, filtre rapide, grille triable, clic -> détail. */
export function ListPage<T>({
  title,
  subtitle,
  columns,
  rows,
  loading,
  error,
  getRowId,
  onRowClick,
  onNew,
  newLabel = "Nouveau",
  onRefresh,
  actions = [],
  filters,
  footer,
  filterPlaceholder = "Filtrer…",
  emptyText,
  notice,
}: ListPageProps<T>) {
  const styles = useStyles();
  const [filter, setFilter] = useState("");
  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!rows) return [];
    if (!q) return rows;
    return rows.filter((r) =>
      columns.some((c) => formatCell(c.accessor(r), c.type, { decimals: c.decimals }).toLowerCase().includes(q)),
    );
  }, [rows, columns, filter]);

  const bar: ActionDef[] = [
    { key: "new", label: newLabel, icon: <AddRegular />, onClick: onNew, hidden: !onNew, primary: true },
    ...actions,
    { key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: onRefresh, hidden: !onRefresh, separatorBefore: true },
  ];

  return (
    <>
      <PageHeader title={title} subtitle={subtitle} />
      <ActionBar actions={bar} />
      <div className={styles.body}>
        <ApiErrorBar error={error} />
        <div className={styles.filters}>
          {filters}
          <Input
            contentBefore={<SearchRegular />}
            placeholder={filterPlaceholder}
            aria-label="Filtre rapide"
            value={filter}
            onChange={(_, d) => setFilter(d.value)}
          />
          {rows ? (
            <span className={styles.count}>
              {visible.length} {visible.length > 1 ? "lignes" : "ligne"}
            </span>
          ) : null}
        </div>
        {notice ? (
          notice
        ) : loading ? (
          <Spinner label="Chargement…" />
        ) : (
          <div className={styles.gridWrap}>
            <DataTable columns={columns} rows={visible} getRowId={getRowId} onRowClick={onRowClick} emptyText={emptyText} ariaLabel={title} />
          </div>
        )}
        {footer}
      </div>
    </>
  );
}
