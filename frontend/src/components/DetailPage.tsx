import { Accordion, AccordionHeader, AccordionItem, AccordionPanel, Spinner, makeStyles, tokens } from "@fluentui/react-components";
import { ArrowClockwiseRegular, DismissRegular, EditRegular, SaveRegular } from "@fluentui/react-icons";
import type { ReactNode } from "react";
import { ActionBar, type ActionDef } from "./ActionBar";
import { ApiErrorBar } from "./ApiErrorBar";
import { PageHeader } from "./PageHeader";

export type DetailMode = "view" | "edit" | "create";

export interface DetailSection {
  key: string;
  title: string;
  content: ReactNode;
  /** Section repliée à l'ouverture (défaut : dépliée). */
  collapsed?: boolean;
}

const useStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "flex", flexDirection: "column", gap: "8px", maxWidth: "1100px" },
  panel: { backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
  grid: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: "12px 24px", padding: "8px 0 12px" },
});

export interface DetailPageProps {
  title: string;
  subtitle?: ReactNode;
  /** Dernier élément du fil d'Ariane (défaut : segment d'URL). */
  crumb?: string;
  mode: DetailMode;
  sections: DetailSection[];
  loading?: boolean;
  error?: unknown;
  onDismissError?: () => void;
  saving?: boolean;
  /** Absent ou faux : l'enregistrement est en lecture seule (aucune action Modifier). */
  canEdit?: boolean;
  onEdit?: () => void;
  onSave?: () => void;
  onCancel?: () => void;
  onRefresh?: () => void;
  /** Actions supplémentaires (Supprimer, Valider…). */
  actions?: ActionDef[];
  fieldLabels?: Record<string, string>;
}

/** Grille de champs d'une section (à utiliser autour des FormField). */
export function FieldGrid({ children }: { children: ReactNode }) {
  const styles = useStyles();
  return <div className={styles.grid}>{children}</div>;
}

/**
 * Modèle de page détail : volet d'actions (Modifier / Enregistrer / Annuler / Actualiser),
 * sections repliables (Accordion), barre d'erreurs de l'API. Le formulaire est fourni par la page
 * (FormField en lecture ou en édition selon `mode`).
 */
export function DetailPage({
  title,
  subtitle,
  crumb,
  mode,
  sections,
  loading,
  error,
  onDismissError,
  saving,
  canEdit,
  onEdit,
  onSave,
  onCancel,
  onRefresh,
  actions = [],
  fieldLabels,
}: DetailPageProps) {
  const styles = useStyles();
  const editing = mode !== "view";
  const bar: ActionDef[] = [
    { key: "edit", label: "Modifier", icon: <EditRegular />, onClick: onEdit, hidden: editing || !canEdit, primary: true },
    { key: "save", label: "Enregistrer", icon: <SaveRegular />, onClick: onSave, hidden: !editing, disabled: saving, primary: true },
    { key: "cancel", label: "Annuler", icon: <DismissRegular />, onClick: onCancel, hidden: !editing, disabled: saving },
    ...actions,
    { key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: onRefresh, hidden: !onRefresh || mode === "create", separatorBefore: true },
  ];
  const open = sections.filter((s) => !s.collapsed).map((s) => s.key);
  return (
    <>
      <PageHeader title={title} subtitle={subtitle} crumb={crumb} />
      <ActionBar actions={bar} />
      <div className={styles.body}>
        <ApiErrorBar error={error} onDismiss={onDismissError} fieldLabels={fieldLabels} />
        {loading ? (
          <Spinner label="Chargement…" />
        ) : (
          <Accordion className={styles.panel} multiple collapsible defaultOpenItems={open}>
            {sections.map((s) => (
              <AccordionItem key={s.key} value={s.key}>
                <AccordionHeader>{s.title}</AccordionHeader>
                <AccordionPanel>{s.content}</AccordionPanel>
              </AccordionItem>
            ))}
          </Accordion>
        )}
      </div>
    </>
  );
}
