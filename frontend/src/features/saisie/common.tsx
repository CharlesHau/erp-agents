import {
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  Select,
  makeStyles,
  tokens,
} from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { foundationApi } from "../../api/foundation";
import { saisieApi } from "../../api/saisie";
import { useEntity } from "../../shell/EntityContext";
import { formatDate, formatDecimal, parseFrenchDate } from "../../lib/format";

/** Date du jour au format ISO (composants locaux, pas de conversion UTC). */
export function todayIso(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Texte saisi "JJ/MM/AAAA" -> ISO ; un texte non reconnu est transmis tel quel (c'est l'API qui le refuse). */
export function dateToApi(text: string): string | null {
  const t = text.trim();
  if (!t) return null;
  return parseFrenchDate(t) || t;
}

/** Saisie d'un montant "1 234,50" -> chaîne décimale "1234.50" (manipulation de texte, sans nombre flottant). */
export function amountToApi(text: string): string | null {
  const t = text.replace(/[\s\u202f\u00a0]/g, "").replace(",", ".");
  return t === "" ? null : t;
}

export const isoToText = (iso: string | null | undefined): string => (iso ? formatDate(iso) : "");

/** Décimales de chaque devise (affichage) et devise comptable de l'entité courante. */
export function useCurrencyDecimals() {
  const { current } = useEntity();
  const { data } = useQuery({ queryKey: ["currencies"], queryFn: foundationApi.listCurrencies });
  const accountingCurrency = current?.accounting_currency ?? "";
  return useMemo(() => {
    const map = new Map((data ?? []).map((c) => [c.code, c.decimals]));
    return {
      accountingCurrency,
      decimals: (code: string | undefined | null): number => (code ? (map.get(code) ?? 2) : 2),
      format: (value: string | null | undefined, code: string | undefined | null): string =>
        value === null || value === undefined || value === "" ? "" : formatDecimal(value, map.get(code ?? "") ?? 2),
    };
  }, [data, accountingCurrency]);
}

/** Un enregistrement appartient à une entité : au changement d'entité courante, retour à l'écran de recherche. */
export function useLeaveOnEntityChange(path: string) {
  const { entity } = useEntity();
  const navigate = useNavigate();
  const initial = useRef(entity);
  useEffect(() => {
    if (entity !== initial.current) navigate(path, { replace: true });
  }, [entity, navigate, path]);
}

export function VoucherLink({ voucher }: { voucher: string | null | undefined }) {
  if (!voucher) return <>—</>;
  return <Link to={`/gl/pieces/${encodeURIComponent(voucher)}`}>{voucher}</Link>;
}

const useDateStyles = makeStyles({ w: { width: "130px" } });

/** Saisie de date au format français ; `onChange` reçoit la date ISO ("" tant qu'elle n'est pas complète). */
export function FrenchDateInput({ value, onChange, ariaLabel }: { value: string; onChange: (iso: string) => void; ariaLabel: string }) {
  const styles = useDateStyles();
  const [text, setText] = useState(isoToText(value));
  return (
    <Input
      className={styles.w}
      aria-label={ariaLabel}
      placeholder="JJ/MM/AAAA"
      value={text}
      onChange={(_, d) => {
        setText(d.value);
        onChange(parseFrenchDate(d.value));
      }}
    />
  );
}

/** Liste déroulante des noms de journaux actifs de l'entité courante. */
export function JournalNameSelect({
  value,
  onChange,
  ariaLabel = "Nom de journal",
  placeholder = "Tous",
}: {
  value: string;
  onChange: (code: string) => void;
  ariaLabel?: string;
  placeholder?: string;
}) {
  const { entity } = useEntity();
  const { data } = useQuery({ queryKey: ["journal-names", entity], queryFn: () => saisieApi.listJournalNames(entity) });
  return (
    <Select aria-label={ariaLabel} value={value} onChange={(_, d) => onChange(d.value)}>
      <option value="">{placeholder}</option>
      {(data ?? []).map((j) => (
        <option key={j.code} value={j.code}>
          {j.code} — {j.description}
        </option>
      ))}
    </Select>
  );
}

/** Boîte de confirmation (suppression…). */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  onConfirm,
  onCancel,
  secondary,
}: {
  secondary?: { label: string; onClick: () => void };
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && d.type === "escapeKeyDown" && onCancel()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{title}</DialogTitle>
          <DialogContent>{children}</DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onCancel}>
              Annuler
            </Button>
            {secondary ? (
              <Button appearance="secondary" onClick={secondary.onClick}>
                {secondary.label}
              </Button>
            ) : null}
            <Button appearance="primary" onClick={onConfirm}>
              {confirmLabel}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

export const useBodyStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "flex", flexDirection: "column", gap: "12px" },
  filters: { display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "12px" },
  box: { backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}`, overflowX: "auto" },
  muted: { color: tokens.colorNeutralForeground3 },
});
