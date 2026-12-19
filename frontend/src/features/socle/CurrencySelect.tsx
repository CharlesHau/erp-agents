import { Select } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { foundationApi } from "../../api/foundation";

export interface CurrencySelectProps {
  value: string;
  onChange: (code: string) => void;
  ariaLabel: string;
  placeholder?: string;
}

/** Liste déroulante des devises du référentiel (valeur = code ISO). */
export function CurrencySelect({ value, onChange, ariaLabel, placeholder = "—" }: CurrencySelectProps) {
  const { data } = useQuery({ queryKey: ["currencies"], queryFn: foundationApi.listCurrencies });
  return (
    <Select aria-label={ariaLabel} value={value} onChange={(_, d) => onChange(d.value)}>
      <option value="">{placeholder}</option>
      {(data ?? []).map((c) => (
        <option key={c.code} value={c.code}>
          {c.code} — {c.name}
        </option>
      ))}
    </Select>
  );
}
