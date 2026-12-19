import { Button, Toolbar, ToolbarDivider, makeStyles, tokens } from "@fluentui/react-components";
import type { ReactElement, ReactNode } from "react";

export interface ActionDef {
  key: string;
  label: string;
  icon?: ReactElement;
  onClick?: () => void;
  disabled?: boolean;
  hidden?: boolean;
  /** Action principale (bouton mis en avant). */
  primary?: boolean;
  /** Insère un séparateur avant l'action. */
  separatorBefore?: boolean;
}

const useStyles = makeStyles({
  bar: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    gap: "2px",
    padding: "4px 16px",
    backgroundColor: tokens.colorNeutralBackground1,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
    minHeight: "40px",
  },
});

/** Volet d'actions en haut de page (équivalent du ruban d'actions des pages liste et détail). */
export function ActionBar({ actions, extra }: { actions: ActionDef[]; extra?: ReactNode }) {
  const styles = useStyles();
  return (
    <Toolbar className={styles.bar} aria-label="Actions de la page" data-testid="action-bar">
      {actions
        .filter((a) => !a.hidden)
        .map((a) => (
          <span key={a.key} style={{ display: "inline-flex", alignItems: "center" }}>
            {a.separatorBefore ? <ToolbarDivider /> : null}
            <Button
              appearance={a.primary ? "primary" : "subtle"}
              size="small"
              icon={a.icon}
              disabled={a.disabled}
              onClick={a.onClick}
            >
              {a.label}
            </Button>
          </span>
        ))}
      {extra}
    </Toolbar>
  );
}
