import { Checkbox, Select } from "@fluentui/react-components";

export interface CodeOption {
  value: string;
  label: string;
}

export interface CodeSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: CodeOption[];
  ariaLabel: string;
  /** Libellé de l'option vide (absent : pas d'option vide). */
  placeholder?: string;
  disabled?: boolean;
}

/** Sélecteur de code de référence (liste déroulante native Fluent, valeur = code métier). */
export function CodeSelect({ value, onChange, options, ariaLabel, placeholder, disabled }: CodeSelectProps) {
  return (
    <Select aria-label={ariaLabel} value={value} disabled={disabled} onChange={(_, d) => onChange(d.value)}>
      {placeholder !== undefined ? <option value="">{placeholder}</option> : null}
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </Select>
  );
}

/** Case à cocher d'un indicateur booléen (éditeur d'un FormField de type `boolean`). */
export function BoolBox({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return <Checkbox aria-label={label} checked={checked} onChange={(_, d) => onChange(d.checked === true)} />;
}

/** Libellé « code — nom » pour les listes de sélection. */
export const codeLabel = (code: string, name: string) => `${code} — ${name}`;
