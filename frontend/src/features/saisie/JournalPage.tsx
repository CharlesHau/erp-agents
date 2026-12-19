import { Badge, Button, Input, Text, makeStyles, mergeClasses, tokens } from "@fluentui/react-components";
import { CheckmarkCircleRegular, DeleteRegular, EditRegular, PlayRegular, AddRegular, ArrowClockwiseRegular, DismissRegular } from "@fluentui/react-icons";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ApiError, toApiErrors, type ApiErrorItem } from "../../api/errors";
import { foundationApi } from "../../api/foundation";
import { saisieApi, type DimensionRule, type JournalLine, type JournalLineIn, type JournalLinePatch } from "../../api/saisie";
import { ActionBar, type ActionDef } from "../../components/ActionBar";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import { DataTable, type ColumnDef } from "../../components/DataTable";
import { PageHeader } from "../../components/PageHeader";
import { useNotify } from "../../components/notifications";
import { formatDate } from "../../lib/format";
import { useEntity } from "../../shell/EntityContext";
import { ConfirmDialog, useLeaveOnEntityChange, amountToApi, dateToApi, isoToText, useBodyStyles, useCurrencyDecimals } from "./common";
import { StatusBadge } from "./JournalListPage";
import { PostingResult } from "./VoucherView";

// ---------------------------------------------------------------------------------------------
// Brouillon de saisie d'une ligne : tout en texte (dates JJ/MM/AAAA, montants en notation française).
// ---------------------------------------------------------------------------------------------
interface Draft {
  accounting_date: string;
  voucher_group: string;
  account: string;
  dims: Record<string, string>;
  description: string;
  currency: string;
  debit: string;
  credit: string;
  reversal_date: string;
  proj_id: string;
  worker: string;
  quantity: string;
}

const NEW_KEY = "new";

function blankDraft(currency: string, carry?: Partial<Draft>): Draft {
  return {
    accounting_date: carry?.accounting_date ?? "",
    voucher_group: carry?.voucher_group ?? "",
    account: "",
    dims: {},
    description: "",
    currency: carry?.currency ?? currency,
    debit: "",
    credit: "",
    reversal_date: "",
    proj_id: "",
    worker: "",
    quantity: "",
  };
}

function draftFromLine(l: JournalLine): Draft {
  const dims: Record<string, string> = {};
  for (const d of l.dimensions) if (d.value && d.source === "ENTERED") dims[d.dimension] = d.value;
  return {
    accounting_date: isoToText(l.accounting_date),
    voucher_group: l.voucher_group ?? "",
    account: l.account,
    dims,
    description: l.description ?? "",
    currency: l.currency,
    debit: l.debit ?? "", // chaîne brute de l'API : jamais tronquée par le formatage
    credit: l.credit ?? "",
    reversal_date: isoToText(l.reversal_date),
    proj_id: l.proj_id ?? "",
    worker: l.worker ?? "",
    quantity: l.quantity ?? "",
  };
}

/** Corps API : on transmet tout ce qui est saisi ; l'API décide de ce qui est valide. */
function draftToBody(d: Draft): JournalLineIn {
  const dimensions: Record<string, string | null> = {};
  for (const [k, v] of Object.entries(d.dims)) dimensions[k] = v.trim() === "" ? null : v.trim();
  return {
    accounting_date: dateToApi(d.accounting_date) ?? "",
    voucher_group: d.voucher_group.trim() || null,
    account: d.account.trim(),
    dimensions,
    description: d.description.trim() || null,
    currency: d.currency.trim(),
    debit: amountToApi(d.debit),
    credit: amountToApi(d.credit),
    reversal_date: dateToApi(d.reversal_date),
    proj_id: d.proj_id.trim() || null,
    worker: d.worker.trim() || null,
    quantity: amountToApi(d.quantity),
  };
}

const RULE_LABEL: Record<string, string> = {
  REQUIRED: "Obligatoire",
  OPTIONAL: "Facultatif",
  FORBIDDEN: "Interdit",
  FIXED: "Imposé",
  DERIVED: "Dérivé",
  DERIVED_FROM_TYPE_MISSION: "Dérivé du type de mission",
  REQUIRED_EXCLUDING: "Obligatoire (valeur exclue)",
};
const SOURCE_LABEL: Record<string, string> = { ENTERED: "saisie", DEFAULT: "défaut", FIXED: "imposée", DERIVED: "dérivée" };

function ruleText(r: DimensionRule | undefined): string {
  if (!r) return "";
  const parts = [RULE_LABEL[r.rule] ?? r.rule];
  if (r.value) parts[0] += r.rule === "REQUIRED_EXCLUDING" ? ` (sauf ${r.value})` : ` : ${r.value}`;
  if (r.default_value) parts.push(`défaut ${r.default_value}${r.is_editable ? "" : " (non modifiable)"}`);
  return parts.join(", ");
}

// Rattachement d'une erreur de l'API à une ligne : champ structuré `line_number` s'il est présent ;
// repli sur le préfixe texte « [pièce G, ligne N] » ou « [ligne N] » (API plus ancienne).
function lineOfError(e: ApiErrorItem): string | null {
  if (typeof e.line_number === "number") return String(e.line_number);
  const m = /^\[(?:pièce [^\]]*?)?ligne (\d+)\]|^\[pièce [^\]]*\]\s*ligne (\d+)\b/.exec(e.message);
  const n = m?.[1] ?? m?.[2];
  return n ?? null;
}

// ---------------------------------------------------------------------------------------------
// Contexte de la grille : les cellules lisent le brouillon ici, ce qui garde les colonnes stables
// (pas de remontage des champs à chaque frappe).
// ---------------------------------------------------------------------------------------------
interface GridRow {
  key: string;
  line: JournalLine | null;
}
interface Ctx {
  editingKey: string;
  draft: Draft;
  setDraft: (patch: Partial<Draft>) => void;
  setDim: (code: string, value: string) => void;
  errorsByRow: Record<string, ApiErrorItem[]>;
  rules: Map<string, DimensionRule>;
  onSave: () => void;
  onEdit: (line: JournalLine) => void;
  onCancel: () => void;
  onDelete: (line: JournalLine) => void;
  readOnly: boolean;
  busy: boolean;
  accountName: string;
  fmt: (v: string | null | undefined, c: string) => string;
}
const GridCtx = createContext<Ctx | null>(null);
function useGrid(): Ctx {
  const c = useContext(GridCtx);
  if (!c) throw new Error("GridCtx manquant");
  return c;
}

const useStyles = makeStyles({
  info: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: "8px 24px", padding: "12px 16px", backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
  label: { display: "block", color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  rules: { fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground2, padding: "4px 8px", backgroundColor: tokens.colorNeutralBackground3 },
  cellInput: { width: "100%", minWidth: 0 },
  num: { textAlign: "right" },
  bad: { color: tokens.colorPaletteRedForeground1, fontWeight: tokens.fontWeightSemibold },
  errs: { margin: 0, paddingLeft: "18px", color: tokens.colorPaletteRedForeground1 },
  totals: { display: "grid", gridTemplateColumns: "auto auto auto auto auto", gap: "2px 24px", padding: "8px 12px", justifyContent: "start", backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
  right: { textAlign: "right", fontVariantNumeric: "tabular-nums" },
  unbalanced: { color: tokens.colorPaletteRedForeground1 },
  rowActions: { display: "flex", gap: "2px" },
});

const COLUMN_LABEL: Record<string, string> = {
  accounting_date: "Date",
  voucher_group: "Groupe de pièce",
  account: "Compte",
  description: "Description",
  currency: "Devise",
  debit: "Débit",
  credit: "Crédit",
  reversal_date: "Date d'extourne",
  proj_id: "Mission",
  worker: "Collaborateur",
  quantity: "Quantité",
};

/** Cellule de la grille : éditeur sur la ligne en édition, texte sinon. */
function Cell({ row, id, dim }: { row: GridRow; id: string; dim?: string }) {
  const g = useGrid();
  const styles = useStyles();
  const editing = !g.readOnly && g.editingKey === row.key;
  const errors = g.errorsByRow[row.key] ?? [];
  const fieldKey = dim ?? id;
  const err = errors.filter((e) => e.field && e.field.toLowerCase() === fieldKey.toLowerCase());
  const errMsg = err.map((e) => e.message).join(" ");

  if (!editing) {
    if (row.line === null) return null;
    const l = row.line;
    let content: React.ReactNode = null;
    if (dim) {
      const v = l.dimensions.find((d) => d.dimension === dim);
      content = v?.value ? (
        <>
          {v.value}
          {v.source && v.source !== "ENTERED" ? (
            <Badge size="small" appearance="outline" style={{ marginLeft: 4 }} title={`Valeur ${SOURCE_LABEL[v.source] ?? v.source} (source ${v.source})`}>
              {SOURCE_LABEL[v.source] ?? v.source}
            </Badge>
          ) : null}
        </>
      ) : null;
    } else {
      switch (id) {
        case "accounting_date": content = formatDate(l.accounting_date); break;
        case "voucher_group": content = l.voucher_group; break;
        case "account": content = l.account; break;
        case "account_name": content = l.account_name; break;
        case "description": content = l.description; break;
        case "currency": content = l.currency; break;
        case "debit": content = g.fmt(l.debit, l.currency); break;
        case "credit": content = g.fmt(l.credit, l.currency); break;
        case "reversal_date": content = l.reversal_date ? formatDate(l.reversal_date) : ""; break;
        case "proj_id": content = l.proj_id; break;
        case "worker": content = l.worker; break;
        case "quantity": content = l.quantity; break;
      }
    }
    return <span className={err.length ? styles.bad : undefined} title={errMsg || undefined} aria-invalid={err.length ? true : undefined}>{content}</span>;
  }

  if (id === "account_name") return <span>{g.accountName}</span>;

  const common = (value: string, onChange: (v: string) => void, label: string, extra?: { list?: string; placeholder?: string; right?: boolean }) => (
    <Input
      className={styles.cellInput}
      size="small"
      aria-label={label}
      aria-invalid={err.length > 0}
      title={errMsg || extra?.placeholder || undefined}
      placeholder={extra?.placeholder}
      value={value}
      input={{ ...(extra?.list ? { list: extra.list } : {}), ...(extra?.right ? { className: styles.num } : {}) }}
      onChange={(_, d) => onChange(d.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter") { e.preventDefault(); g.onSave(); }
        else if (e.key === "Escape") { e.preventDefault(); g.onCancel(); }
      }}
      {...(err.length > 0 ? { style: { outline: `1px solid ${tokens.colorPaletteRedBorder2}` } } : {})}
    />
  );

  if (dim) {
    const rule = g.rules.get(dim);
    return common(g.draft.dims[dim] ?? "", (v) => g.setDim(dim, v), `Segment ${dim}`, { list: `dl-dim-${dim}`, placeholder: ruleText(rule) || undefined });
  }
  const d = g.draft;
  switch (id) {
    case "accounting_date": return common(d.accounting_date, (v) => g.setDraft({ accounting_date: v }), "Date", { placeholder: "JJ/MM/AAAA" });
    case "voucher_group": return common(d.voucher_group, (v) => g.setDraft({ voucher_group: v }), "Groupe de pièce", { placeholder: "auto" });
    case "account": return common(d.account, (v) => g.setDraft({ account: v }), "Compte", { list: "dl-accounts" });
    case "description": return common(d.description, (v) => g.setDraft({ description: v }), "Description");
    case "currency": return common(d.currency, (v) => g.setDraft({ currency: v.toUpperCase() }), "Devise", { list: "dl-currencies" });
    case "debit": return common(d.debit, (v) => g.setDraft({ debit: v }), "Débit", { right: true });
    case "credit": return common(d.credit, (v) => g.setDraft({ credit: v }), "Crédit", { right: true });
    case "reversal_date": return common(d.reversal_date, (v) => g.setDraft({ reversal_date: v }), "Date d'extourne", { placeholder: "JJ/MM/AAAA" });
    case "proj_id": return common(d.proj_id, (v) => g.setDraft({ proj_id: v }), "Mission");
    case "worker": return common(d.worker, (v) => g.setDraft({ worker: v }), "Collaborateur");
    case "quantity": return common(d.quantity, (v) => g.setDraft({ quantity: v }), "Quantité", { right: true });
  }
  return null;
}

function RowActions({ row }: { row: GridRow }) {
  const g = useGrid();
  const styles = useStyles();
  if (g.readOnly) return null;
  if (row.line === null) {
    return g.editingKey === NEW_KEY ? (
      <Button size="small" appearance="primary" icon={<AddRegular />} disabled={g.busy} onClick={g.onSave} aria-label="Ajouter la ligne">
        Ajouter
      </Button>
    ) : null;
  }
  const line = row.line;
  if (g.editingKey === row.key) {
    return (
      <span className={styles.rowActions}>
        <Button size="small" appearance="primary" icon={<CheckmarkCircleRegular />} disabled={g.busy} onClick={g.onSave} aria-label={`Enregistrer la ligne ${line.line_number}`} />
        <Button size="small" appearance="subtle" icon={<DismissRegular />} onClick={g.onCancel} aria-label="Annuler la modification" />
      </span>
    );
  }
  return (
    <span className={styles.rowActions}>
      <Button size="small" appearance="subtle" icon={<EditRegular />} onClick={() => g.onEdit(line)} aria-label={`Modifier la ligne ${line.line_number}`} />
      <Button size="small" appearance="subtle" icon={<DeleteRegular />} onClick={() => g.onDelete(line)} aria-label={`Supprimer la ligne ${line.line_number}`} />
    </span>
  );
}

// ---------------------------------------------------------------------------------------------

export function JournalPage() {
  const { number = "" } = useParams();
  const { entity } = useEntity();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const styles = useStyles();
  const body = useBodyStyles();
  const cur = useCurrencyDecimals();
  const wrap = useRef<HTMLDivElement>(null);

  const journalQ = useQuery({ queryKey: ["journal", entity, number], queryFn: () => saisieApi.getJournal(entity, number) });
  const journal = journalQ.data;
  const draftStatus = journal?.status === "DRAFT";

  // Référentiels de saisie.
  const ledgerQ = useQuery({ queryKey: ["ledger", entity], queryFn: () => saisieApi.getLedger(entity) });
  const chart = ledgerQ.data?.chart_of_accounts ?? "";
  const accountsQ = useQuery({ queryKey: ["accounts-active", chart], queryFn: () => saisieApi.listAccounts(chart), enabled: !!chart });
  const dimsQ = useQuery({ queryKey: ["dimensions"], queryFn: saisieApi.listDimensions });
  const dimensions = useMemo(() => [...(dimsQ.data ?? [])].sort((a, b) => a.display_order - b.display_order), [dimsQ.data]);
  const valueQs = useQueries({
    queries: dimensions.map((d) => ({
      queryKey: ["dimension-values", d.code, entity],
      queryFn: () => saisieApi.listDimensionValues(d.code, entity),
    })),
  });
  const currenciesQ = useQuery({ queryKey: ["currencies"], queryFn: foundationApi.listCurrencies });

  // Brouillon et ligne en cours d'édition.
  const [editingKey, setEditingKey] = useState(NEW_KEY);
  const [draftRaw, setDraftState] = useState<Draft>(() => blankDraft(""));
  // Devise comptable de l'entité par défaut tant que l'utilisateur n'en a pas saisi une autre.
  const draft = useMemo(() => (draftRaw.currency ? draftRaw : { ...draftRaw, currency: cur.accountingCurrency }), [draftRaw, cur.accountingCurrency]);
  const [lineError, setLineError] = useState<{ key: string; error: unknown } | null>(null);
  const [result, setResult] = useState<{ error?: unknown; posting?: Awaited<ReturnType<typeof saisieApi.post>> } | null>(null);
  const [focusTick, setFocusTick] = useState(0);
  const [lineToDelete, setLineToDelete] = useState<JournalLine | null>(null);

  const setDraft = useCallback((patch: Partial<Draft>) => setDraftState((d) => ({ ...d, ...patch })), []);
  const setDim = useCallback((code: string, value: string) => setDraftState((d) => ({ ...d, dims: { ...d.dims, [code]: value } })), []);

  // Règles d'axes du compte saisi.
  const accountNumber = draft.account.trim();
  const accountKnown = (accountsQ.data ?? []).find((a) => a.account_number === accountNumber);
  const rulesQ = useQuery({
    queryKey: ["account-rules", chart, accountNumber],
    queryFn: () => saisieApi.listAccountRules(chart, accountNumber),
    enabled: !!chart && !!accountKnown && draftStatus,
  });
  const rules = useMemo(() => new Map((accountKnown ? (rulesQ.data ?? []) : []).map((r) => [r.dimension, r])), [rulesQ.data, accountKnown]);

  // Erreurs rattachées aux lignes.
  const errorsByRow = useMemo(() => {
    const out: Record<string, ApiErrorItem[]> = {};
    if (lineError) out[lineError.key] = toApiErrors(lineError.error);
    for (const e of toApiErrors(result?.error)) {
      const n = lineOfError(e);
      if (n) (out[n] ??= []).push(e);
    }
    return out;
  }, [lineError, result?.error]);
  const generalErrors = useMemo(() => toApiErrors(result?.error).filter((e) => !lineOfError(e)), [result?.error]);

  const invalidate = async () => {
    await Promise.all([client.invalidateQueries({ queryKey: ["journal", entity, number] }), client.invalidateQueries({ queryKey: ["journals"] })]);
  };

  const resetEditor = (carry?: Partial<Draft>) => {
    setEditingKey(NEW_KEY);
    setDraftState(blankDraft(cur.accountingCurrency, carry));
    setFocusTick((t) => t + 1);
  };

  const saveLine = useMutation({
    mutationFn: async () => {
      const lineNo = editingKey === NEW_KEY ? null : Number(editingKey);
      const b = draftToBody(draft);
      return lineNo === null ? saisieApi.addLine(entity, number, b) : saisieApi.patchLine(entity, number, lineNo, b as JournalLinePatch);
    },
    onMutate: () => { setLineError(null); setResult(null); },
    onSuccess: async (saved) => {
      await invalidate();
      resetEditor({ accounting_date: isoToText(saved.accounting_date), voucher_group: saved.voucher_group ?? "", currency: saved.currency });
    },
    onError: (error) => setLineError({ key: editingKey, error }),
  });

  const removeLine = useMutation({
    mutationFn: (l: JournalLine) => saisieApi.deleteLine(entity, number, l.line_number),
    onSuccess: async (_, l) => {
      setLineToDelete(null);
      await invalidate();
      if (editingKey === String(l.line_number)) resetEditor();
      notify.success(`Ligne ${l.line_number} supprimée.`);
    },
    onError: (error, l) => { setLineToDelete(null); setLineError({ key: String(l.line_number), error }); },
  });

  const post = useMutation({
    mutationFn: (dryRun: boolean) => saisieApi.post(entity, number, dryRun),
    onMutate: () => { setLineError(null); setResult(null); },
    onSuccess: async (posting) => {
      setResult({ posting });
      if (!posting.dry_run) {
        await invalidate();
        await client.invalidateQueries({ queryKey: ["entries"] });
        notify.success(`Journal ${number} validé.`);
      }
    },
    onError: (error) => setResult({ error }),
  });

  const deleteJournal = useMutation({
    mutationFn: () => saisieApi.deleteJournal(entity, number),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["journals"] });
      notify.success(`Journal ${number} supprimé.`);
      navigate("/gl/journaux");
    },
  });
  const [confirmJournalDelete, setConfirmJournalDelete] = useState(false);
  const [confirmPost, setConfirmPost] = useState(false);
  useLeaveOnEntityChange("/gl/journaux");

  // Focus : sur le compte de la nouvelle ligne (la date est reportée de la ligne précédente).
  useEffect(() => {
    if (focusTick === 0) return;
    const el = wrap.current?.querySelector<HTMLInputElement>(`input[aria-label="${draft.accounting_date ? "Compte" : "Date"}"]`);
    el?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusTick]);

  const startEdit = useCallback((l: JournalLine) => {
    setLineError(null);
    setEditingKey(String(l.line_number));
    setDraftState(draftFromLine(l));
    setFocusTick((t) => t + 1);
  }, []);

  const ctx: Ctx = {
    editingKey,
    draft,
    setDraft,
    setDim,
    errorsByRow,
    rules,
    onSave: () => { if (!saveLine.isPending) saveLine.mutate(); },
    onEdit: startEdit,
    onCancel: () => { setLineError(null); resetEditor(); },
    onDelete: setLineToDelete,
    readOnly: !draftStatus,
    busy: saveLine.isPending,
    accountName: accountKnown?.name ?? "",
    fmt: (v, c) => cur.format(v, c),
  };

  const columns = useMemo<ColumnDef<GridRow>[]>(() => {
    const cell = (id: string, header: string, width: number, extra?: Partial<ColumnDef<GridRow>>, dim?: string): ColumnDef<GridRow> => ({
      id: dim ? `dim:${dim}` : id, header, width, sortable: false,
      accessor: () => "",
      renderCell: (row) => <Cell row={row} id={id} dim={dim} />,
      ...extra,
    });
    return [
      { id: "n", header: "N°", type: "integer", width: 50, sortable: false, accessor: (r) => r.line?.line_number ?? "", renderCell: (r) => (r.line ? String(r.line.line_number) : "+") },
      cell("accounting_date", "Date", 110),
      cell("voucher_group", "Groupe de pièce", 110),
      cell("account", "Compte", 100),
      cell("account_name", "Libellé du compte", 170),
      ...dimensions.map((d) => cell("dim", d.name, 120, undefined, d.code)),
      cell("description", "Description", 170),
      cell("currency", "Devise", 70),
      cell("debit", "Débit", 120, { type: "amount" }),
      cell("credit", "Crédit", 120, { type: "amount" }),
      cell("reversal_date", "Date d'extourne", 110),
      cell("proj_id", "Mission", 100),
      cell("worker", "Collaborateur", 110),
      cell("quantity", "Quantité", 90, { type: "amount" }),
      { id: "actions", header: "", width: 110, sortable: false, accessor: () => "", renderCell: (r) => <RowActions row={r} /> },
    ];
  }, [dimensions]);

  // Largeur minimale de la grille : somme des largeurs de colonnes (défilement horizontal au-delà).
  const gridWidth = columns.reduce((n, c) => n + (c.width ?? 160), 0) + 24;

  const rows = useMemo<GridRow[]>(() => {
    const r: GridRow[] = (journal?.lines ?? []).map((l) => ({ key: String(l.line_number), line: l }));
    if (draftStatus) r.push({ key: NEW_KEY, line: null });
    return r;
  }, [journal?.lines, draftStatus]);

  const actions: ActionDef[] = [
    { key: "dry", label: "Simuler la validation", icon: <PlayRegular />, onClick: () => post.mutate(true), hidden: !draftStatus, disabled: post.isPending },
    { key: "post", label: "Valider", icon: <CheckmarkCircleRegular />, onClick: () => setConfirmPost(true), hidden: !draftStatus, primary: true, disabled: post.isPending },
    { key: "del", label: "Supprimer le journal", icon: <DeleteRegular />, onClick: () => setConfirmJournalDelete(true), hidden: !draftStatus, separatorBefore: true },
    { key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: () => void journalQ.refetch(), separatorBefore: true },
  ];

  const lineErrorGroups = Object.entries(errorsByRow).filter(([, v]) => v.length > 0);
  const rulesLine = [...rules.values()].length > 0 && draftStatus && editingKey !== "" ? [...rules.values()] : [];

  return (
    <>
      <PageHeader title={journal ? `Journal ${journal.journal_number}` : "Journal"} crumb={number} />
      <ActionBar actions={actions} />
      <div className={body.body} ref={wrap}>
        <ApiErrorBar error={journalQ.error ?? deleteJournal.error} />
        <ApiErrorBar error={generalErrors.length > 0 ? new ApiError(422, generalErrors) : null} />
        {journal ? (
          <div className={styles.info} aria-label="En-tête du journal">
            <div><span className={styles.label}>Numéro</span><Text>{journal.journal_number}</Text></div>
            <div><span className={styles.label}>Nom de journal</span><Text>{journal.journal_name}</Text></div>
            <div><span className={styles.label}>Description</span><Text>{journal.description ?? "—"}</Text></div>
            <div><span className={styles.label}>Statut</span><StatusBadge status={journal.status} /></div>
            {journal.posted_at ? <div><span className={styles.label}>Validé le</span><Text>{new Date(journal.posted_at).toLocaleString("fr-FR")}</Text></div> : null}
          </div>
        ) : null}

        {result?.posting ? <PostingResult posting={result.posting} /> : null}

        {draftStatus && rulesLine.length > 0 ? (
          <div className={styles.rules} data-testid="account-rules">
            <strong>Règles du compte {accountNumber}{accountKnown ? ` — ${accountKnown.name}` : ""} : </strong>
            {rulesLine.map((r) => `${dimensions.find((d) => d.code === r.dimension)?.name ?? r.dimension} = ${ruleText(r)}`).join(" ; ")}
          </div>
        ) : null}

        <GridCtx.Provider value={ctx}>
          <div className={body.box} aria-busy={journalQ.isLoading}>
            <div style={{ minWidth: gridWidth }}>
            <DataTable
              columns={columns}
              rows={rows}
              getRowId={(r) => r.key}
              ariaLabel="Lignes du journal"
              sortable={false}
              focusMode="none"
              emptyText={journalQ.isLoading ? "Chargement…" : undefined}
            />
            </div>
          </div>
        </GridCtx.Provider>

        {lineErrorGroups.length > 0 ? (
          <div role="alert" data-testid="line-errors">
            {lineErrorGroups.map(([key, errs]) => (
              <div key={key}>
                <Text weight="semibold">{key === NEW_KEY ? "Nouvelle ligne" : `Ligne ${key}`}</Text>
                <ul className={styles.errs}>
                  {errs.map((e, i) => (
                    <li key={i}>
                      <strong>{e.code}</strong> — {e.message}
                      {e.field ? <span> (segment ou champ : {COLUMN_LABEL[e.field] ?? dimensions.find((d) => d.code === e.field)?.name ?? e.field})</span> : null}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : null}

        {journal && journal.summary.length > 0 ? (
          <div>
            <Text weight="semibold">Totaux par pièce et par devise</Text>
            <div className={mergeClasses(styles.totals)} data-testid="journal-totals" role="table" aria-label="Totaux par pièce">
              <span role="columnheader" className={styles.label}>Pièce</span>
              <span role="columnheader" className={styles.label}>Devise</span>
              <span role="columnheader" className={mergeClasses(styles.label, styles.right)}>Total débit</span>
              <span role="columnheader" className={mergeClasses(styles.label, styles.right)}>Total crédit</span>
              <span role="columnheader" className={mergeClasses(styles.label, styles.right)}>Écart</span>
              {journal.summary.map((s) => {
                const k = `${s.voucher_group ?? ""}/${s.currency}`;
                const zero = /^[-+]?0*(\.0*)?$/.test(s.difference);
                return (
                  <span key={k} role="row" style={{ display: "contents" }}>
                    <span role="cell">{s.voucher_group ?? "(auto)"}</span>
                    <span role="cell">{s.currency}</span>
                    <span role="cell" className={styles.right}>{cur.format(s.total_debit, s.currency)}</span>
                    <span role="cell" className={styles.right}>{cur.format(s.total_credit, s.currency)}</span>
                    <span role="cell" className={mergeClasses(styles.right, !zero && styles.unbalanced)}>{cur.format(s.difference, s.currency)}</span>
                  </span>
                );
              })}
            </div>
            <Text className={body.muted} size={200}>Totaux fournis par l'API ; l'équilibre est contrôlé à la validation.</Text>
          </div>
        ) : null}
      </div>

      <datalist id="dl-accounts">
        {(accountsQ.data ?? []).map((a) => (
          <option key={a.account_number} value={a.account_number} label={a.name} />
        ))}
      </datalist>
      <datalist id="dl-currencies">
        {(currenciesQ.data ?? []).map((c) => (
          <option key={c.code} value={c.code} label={c.name} />
        ))}
      </datalist>
      {dimensions.map((d, i) => (
        <datalist key={d.code} id={`dl-dim-${d.code}`}>
          {(valueQs[i]?.data ?? []).filter((v) => !v.is_header).map((v) => (
            <option key={v.value} value={v.value} label={v.name} />
          ))}
        </datalist>
      ))}

      <ConfirmDialog open={lineToDelete !== null} title="Supprimer la ligne" confirmLabel="Supprimer" onCancel={() => setLineToDelete(null)} onConfirm={() => lineToDelete && removeLine.mutate(lineToDelete)}>
        Supprimer la ligne {lineToDelete?.line_number} du journal {number} ?
      </ConfirmDialog>
      <ConfirmDialog
        open={confirmPost}
        title="Valider le journal"
        confirmLabel="Valider"
        onCancel={() => setConfirmPost(false)}
        onConfirm={() => { setConfirmPost(false); post.mutate(false); }}
        secondary={{ label: "Simuler d'abord", onClick: () => { setConfirmPost(false); post.mutate(true); } }}
      >
        Valider le journal {number} ? Les pièces seront définitives ; seule une contre-passation permettra de corriger.
      </ConfirmDialog>
      <ConfirmDialog open={confirmJournalDelete} title="Supprimer le journal" confirmLabel="Supprimer" onCancel={() => setConfirmJournalDelete(false)} onConfirm={() => { setConfirmJournalDelete(false); deleteJournal.mutate(); }}>
        Supprimer le brouillon {number} et ses lignes ?
      </ConfirmDialog>
    </>
  );
}
