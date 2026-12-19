import { Button, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle, makeStyles, tokens } from "@fluentui/react-components";
import { DismissRegular } from "@fluentui/react-icons";
import { toApiErrors } from "../api/errors";

const useStyles = makeStyles({
  list: { margin: 0, paddingLeft: "18px" },
  code: { fontFamily: tokens.fontFamilyMonospace, fontWeight: tokens.fontWeightSemibold },
  field: { color: tokens.colorNeutralForeground3 },
});

export interface ApiErrorBarProps {
  /** ApiError, Error ou null : tout ce que renvoie une requête ou une mutation en échec. */
  error: unknown;
  onDismiss?: () => void;
  /** Libellés lisibles des champs (clé API -> libellé), pour « Champ : Libellé ». */
  fieldLabels?: Record<string, string>;
}

/** Affiche toutes les erreurs du format ADR-001 (code, message, champ), réseau compris. */
export function ApiErrorBar({ error, onDismiss, fieldLabels }: ApiErrorBarProps) {
  const styles = useStyles();
  const items = toApiErrors(error);
  if (items.length === 0) return null;
  return (
    <MessageBar intent="error" layout="multiline" role="alert" data-testid="api-error-bar">
      <MessageBarBody>
        <MessageBarTitle>{items.length > 1 ? `${items.length} erreurs` : "Erreur"}</MessageBarTitle>
        <ul className={styles.list}>
          {items.map((e, i) => (
            <li key={`${e.code}-${e.field ?? ""}-${i}`}>
              <span className={styles.code}>{e.code}</span> — {e.message}
              {e.field ? <span className={styles.field}> (champ : {fieldLabels?.[e.field] ?? e.field})</span> : null}
            </li>
          ))}
        </ul>
      </MessageBarBody>
      {onDismiss ? (
        <MessageBarActions
          containerAction={<Button appearance="transparent" aria-label="Fermer" icon={<DismissRegular />} onClick={onDismiss} />}
        />
      ) : null}
    </MessageBar>
  );
}
