import { Field, Text, makeStyles, mergeClasses, tokens } from "@fluentui/react-components";
import type { ReactElement, ReactNode } from "react";
import { fieldErrorMessage } from "../api/errors";
import { formatCell, type CellValue, type ColumnType } from "../lib/format";

const useStyles = makeStyles({
  readonly: { minHeight: "32px", display: "flex", alignItems: "center", color: tokens.colorNeutralForeground1 },
  right: { justifyContent: "flex-end" },
  mono: { fontFamily: tokens.fontFamilyMonospace },
});

export interface FormFieldProps {
  label: string;
  /** Clé du champ côté API : sert à rattacher et mettre en évidence l'erreur de l'API. */
  name: string;
  /** Erreur de la dernière requête (ApiError…) ; seules celles dont `field === name` s'affichent ici. */
  error?: unknown;
  /** Mode lecture : valeur affichée au lieu de l'éditeur. */
  readOnly?: boolean;
  value?: CellValue;
  type?: ColumnType;
  decimals?: number;
  required?: boolean;
  hint?: string;
  /** Éditeur (Input, Select…), utilisé quand `readOnly` est faux. */
  children?: ReactNode;
}

/** Champ de formulaire D365 : libellé, valeur en lecture ou éditeur, erreur de l'API surlignée. */
export function FormField({ label, name, error, readOnly, value, type, decimals, required, hint, children }: FormFieldProps) {
  const styles = useStyles();
  const message = fieldErrorMessage(error, name);
  const right = type === "amount" || type === "rate" || type === "integer";
  return (
    <Field
      label={label}
      required={required && !readOnly}
      hint={hint && !readOnly ? hint : undefined}
      validationState={message ? "error" : "none"}
      validationMessage={message}
    >
      {readOnly ? (
        <Text className={mergeClasses(styles.readonly, right && styles.right, type === "code" && styles.mono)}>
          {formatCell(value, type, { decimals }) || "—"}
        </Text>
      ) : (
        (children as ReactElement)
      )}
    </Field>
  );
}
