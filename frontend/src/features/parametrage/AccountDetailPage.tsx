import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ApiError, type ApiErrorItem, toApiErrors } from "../../api/errors";
import { ledgerApi, type DimensionRule, type MainAccount } from "../../api/ledger";
import { DataTable, type ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";
import { BoolBox, CodeSelect } from "./controls";
import { ruleLabel } from "./rules";

const LABELS: Record<string, string> = {
  account_number: "Compte",
  name: "Libellé",
  account_class: "Classe",
  account_type: "Type",
  origin: "Origine",
  reporting_nature: "Nature de reporting",
  is_active: "Actif",
  allow_manual_entry: "Saisie manuelle autorisée",
  is_control_account: "Compte collectif",
  party_group_code: "Groupe de tiers",
  is_bank: "Compte bancaire",
  is_fixed_asset: "Immobilisation",
  requires_reversal_date: "Date d'extourne requise",
  must_be_zero_at_closing: "Soldé à la clôture",
  is_statistical: "Statistique",
  posting_event: "Événement de comptabilisation",
  default_value: "Valeur par défaut",
  is_editable: "Modifiable",
};

interface Draft {
  account_number: string;
  name: string;
  account_type: string;
  origin: string;
  reporting_nature: string;
  is_active: boolean;
  allow_manual_entry: boolean;
  is_control_account: boolean;
  party_group_code: string;
  is_bank: boolean;
  is_fixed_asset: boolean;
  requires_reversal_date: boolean;
  must_be_zero_at_closing: boolean;
  posting_event: string;
}

const EMPTY: Draft = {
  account_number: "",
  name: "",
  account_type: "",
  origin: "",
  reporting_nature: "",
  is_active: true,
  allow_manual_entry: true,
  is_control_account: false,
  party_group_code: "",
  is_bank: false,
  is_fixed_asset: false,
  requires_reversal_date: false,
  must_be_zero_at_closing: false,
  posting_event: "",
};

interface RuleDraft {
  default_value: string;
  is_editable: boolean;
}

/** Valeurs actives d'une dimension, pour choisir la valeur par défaut d'une règle d'axe. */
function useDimensionValues(dimension: string, enabled: boolean) {
  return useQuery({ queryKey: ["dimension-values", dimension, "active"], queryFn: () => ledgerApi.listValues(dimension, true), enabled });
}

function RuleDefaultSelect({ rule, value, onChange }: { rule: DimensionRule; value: string; onChange: (v: string) => void }) {
  const values = useDimensionValues(rule.dimension, true);
  const options = (values.data ?? []).filter((v) => !v.is_header).map((v) => ({ value: v.value, label: `${v.value} — ${v.name}` }));
  // La valeur courante reste sélectionnable même si la liste n'est pas (encore) chargée.
  if (value && !options.some((o) => o.value === value)) options.unshift({ value, label: value });
  return <CodeSelect ariaLabel={`Valeur par défaut ${rule.dimension}`} value={value} onChange={onChange} options={options} placeholder="—" />;
}

/** Détail d'un compte principal : Général, Contrôles, Reporting, Structure de compte (règles d'axes). */
export function AccountDetailPage({ create = false }: { create?: boolean }) {
  const { chart = "", number = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [ruleDrafts, setRuleDrafts] = useState<Record<string, RuleDraft>>({});

  const account = useQuery({ queryKey: ["account", chart, number], queryFn: () => ledgerApi.getAccount(chart, number), enabled: !create });
  const rules = useQuery({ queryKey: ["account-rules", chart, number], queryFn: () => ledgerApi.listAccountRules(chart, number), enabled: !create });
  const siblings = useQuery({ queryKey: ["accounts", chart], queryFn: () => ledgerApi.listAccounts(chart), enabled: create });
  const natures = useQuery({ queryKey: ["natures"], queryFn: ledgerApi.listNatures, enabled: create });
  const a = account.data;

  const save = useMutation({
    mutationFn: async (): Promise<MainAccount> => {
      if (create) {
        return ledgerApi.createAccount(chart, {
          account_number: draft.account_number,
          name: draft.name,
          account_type: draft.account_type,
          origin: draft.origin || null,
          reporting_nature: draft.reporting_nature || null,
          allow_manual_entry: draft.allow_manual_entry,
          is_control_account: draft.is_control_account,
          party_group_code: draft.party_group_code || null,
          is_bank: draft.is_bank,
          is_fixed_asset: draft.is_fixed_asset,
          requires_reversal_date: draft.requires_reversal_date,
          must_be_zero_at_closing: draft.must_be_zero_at_closing,
          posting_event: draft.posting_event || null,
          is_active: draft.is_active,
        });
      }
      // Compte puis règles d'axes : chaque appel est indépendant, toutes les erreurs de l'API sont remontées.
      const errors: ApiErrorItem[] = [];
      let status = 422;
      const collect = (e: unknown) => {
        if (e instanceof ApiError) status = e.status;
        errors.push(...toApiErrors(e));
      };
      let result = a as MainAccount;
      if (a && (draft.name !== a.name || draft.is_active !== a.is_active || draft.allow_manual_entry !== a.allow_manual_entry)) {
        try {
          result = await ledgerApi.patchAccount(chart, number, {
            name: draft.name,
            is_active: draft.is_active,
            allow_manual_entry: draft.allow_manual_entry,
          });
        } catch (e) {
          collect(e);
        }
      }
      for (const r of rules.data ?? []) {
        const d = ruleDrafts[r.dimension];
        if (!d) continue;
        const body: { default_value?: string | null; is_editable?: boolean } = {};
        if (d.default_value !== (r.default_value ?? "")) body.default_value = d.default_value || null;
        if (d.is_editable !== r.is_editable) body.is_editable = d.is_editable;
        if (Object.keys(body).length === 0) continue;
        try {
          await ledgerApi.patchAccountRule(chart, number, r.dimension, body);
        } catch (e) {
          collect(e);
        }
      }
      if (errors.length > 0) throw new ApiError(status, errors);
      return result;
    },
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["accounts", chart] });
      await client.invalidateQueries({ queryKey: ["account-rules", chart] });
      await client.invalidateQueries({ queryKey: ["chart-rules", chart] });
      await client.invalidateQueries({ queryKey: ["charts"] });
      client.setQueryData(["account", chart, saved.account_number], saved);
      notify.success(create ? `Compte ${saved.account_number} créé.` : `Compte ${saved.account_number} enregistré.`);
      setEditing(false);
      if (create) navigate(`/gl/comptes-principaux/${encodeURIComponent(chart)}/${encodeURIComponent(saved.account_number)}`);
    },
    // Une sauvegarde partielle (compte enregistré, règle refusée) doit rafraîchir l'affichage.
    onError: async () => {
      await client.invalidateQueries({ queryKey: ["account", chart, number] });
      await client.invalidateQueries({ queryKey: ["account-rules", chart, number] });
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const types = [...new Set((siblings.data ?? []).map((x) => x.account_type))].sort();
  const natureCodes = (natures.data ?? []).flatMap((n) => [n, ...n.children]).filter((n) => !n.is_header);
  const err = save.error;

  const ruleColumns: ColumnDef<DimensionRule>[] = [
    { id: "dimension", header: "Dimension", type: "code", accessor: (r) => r.dimension, width: 160 },
    { id: "rule", header: "Règle", accessor: (r) => ruleLabel(r.rule), width: 220 },
    { id: "value", header: "Valeur imposée", type: "code", accessor: (r) => r.value, width: 130 },
    {
      id: "default",
      header: "Valeur par défaut",
      type: "code",
      accessor: (r) => r.default_value,
      width: 220,
      renderCell: (r, f) =>
        mode === "edit" ? (
          <RuleDefaultSelect rule={r} value={ruleDrafts[r.dimension]?.default_value ?? ""} onChange={(v) => setRuleDrafts((d) => ({ ...d, [r.dimension]: { is_editable: r.is_editable, ...d[r.dimension], default_value: v } }))} />
        ) : (
          f
        ),
    },
    {
      id: "editable",
      header: "Modifiable",
      type: "boolean",
      accessor: (r) => r.is_editable,
      width: 110,
      renderCell: (r, f) =>
        mode === "edit" ? (
          <BoolBox
            label={`Modifiable ${r.dimension}`}
            checked={ruleDrafts[r.dimension]?.is_editable ?? r.is_editable}
            onChange={(v) => setRuleDrafts((d) => ({ ...d, [r.dimension]: { default_value: r.default_value ?? "", ...d[r.dimension], is_editable: v } }))}
          />
        ) : (
          f
        ),
    },
  ];

  const bool = (key: keyof Draft & keyof MainAccount, locked: boolean) => (
    <FormField label={LABELS[key] ?? key} name={key} type="boolean" error={err} readOnly={readOnly || locked} value={a?.[key] as boolean | undefined}>
      <BoolBox label={LABELS[key] ?? key} checked={draft[key] as boolean} onChange={(v) => set(key, v as Draft[typeof key])} />
    </FormField>
  );

  return (
    <DetailPage
      title={create ? "Nouveau compte principal" : a ? `${a.account_number} — ${a.name}` : number}
      subtitle={`Plan ${chart}`}
      crumb={create ? "Nouveau compte" : number}
      mode={mode}
      loading={!create && account.isLoading}
      error={err ?? account.error ?? rules.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!a}
      onEdit={() => {
        if (!a) return;
        save.reset();
        setDraft({
          ...EMPTY,
          ...a,
          origin: a.origin ?? "",
          reporting_nature: a.reporting_nature ?? "",
          party_group_code: a.party_group_code ?? "",
          posting_event: a.posting_event ?? "",
        });
        setRuleDrafts(
          Object.fromEntries((rules.data ?? []).map((r) => [r.dimension, { default_value: r.default_value ?? "", is_editable: r.is_editable }])),
        );
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate(`/gl/comptes-principaux?chart=${encodeURIComponent(chart)}`);
        else setEditing(false);
      }}
      onRefresh={() => {
        void account.refetch();
        void rules.refetch();
      }}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.account_number ?? ""} name="account_number" type="code" required error={err} readOnly={!create} value={a?.account_number}>
                <Input aria-label={LABELS.account_number} value={draft.account_number} maxLength={6} onChange={(_, d) => set("account_number", d.value)} />
              </FormField>
              <FormField label={LABELS.name ?? ""} name="name" required error={err} readOnly={readOnly} value={a?.name}>
                <Input aria-label={LABELS.name} value={draft.name} onChange={(_, d) => set("name", d.value)} />
              </FormField>
              {create ? null : <FormField label={LABELS.account_class ?? ""} name="account_class" type="code" readOnly value={a?.account_class} />}
              <FormField label={LABELS.account_type ?? ""} name="account_type" required error={err} readOnly={!create} value={a?.account_type} hint="Non modifiable après création.">
                <CodeSelect ariaLabel={LABELS.account_type ?? ""} value={draft.account_type} onChange={(v) => set("account_type", v)} options={types.map((t) => ({ value: t, label: t }))} placeholder="—" />
              </FormField>
              <FormField label={LABELS.origin ?? ""} name="origin" readOnly={!create} value={a?.origin}>
                <Input aria-label={LABELS.origin} value={draft.origin} onChange={(_, d) => set("origin", d.value)} />
              </FormField>
              {bool("is_active", false)}
            </FieldGrid>
          ),
        },
        {
          key: "controls",
          title: "Contrôles",
          content: (
            <FieldGrid>
              {bool("allow_manual_entry", false)}
              {bool("is_control_account", !create)}
              <FormField label={LABELS.party_group_code ?? ""} name="party_group_code" type="code" error={err} readOnly={!create} value={a?.party_group_code}>
                <Input aria-label={LABELS.party_group_code} value={draft.party_group_code} onChange={(_, d) => set("party_group_code", d.value)} />
              </FormField>
              {bool("is_bank", !create)}
              {bool("is_fixed_asset", !create)}
              {bool("requires_reversal_date", !create)}
              {bool("must_be_zero_at_closing", !create)}
              {create ? null : <FormField label={LABELS.is_statistical ?? ""} name="is_statistical" type="boolean" readOnly value={a?.is_statistical} />}
              <FormField label={LABELS.posting_event ?? ""} name="posting_event" readOnly={!create} value={a?.posting_event}>
                <Input aria-label={LABELS.posting_event} value={draft.posting_event} onChange={(_, d) => set("posting_event", d.value)} />
              </FormField>
            </FieldGrid>
          ),
        },
        {
          key: "reporting",
          title: "Reporting",
          content: (
            <FieldGrid>
              <FormField label={LABELS.reporting_nature ?? ""} name="reporting_nature" type="code" error={err} readOnly={!create} value={a?.reporting_nature}>
                <CodeSelect
                  ariaLabel={LABELS.reporting_nature ?? ""}
                  value={draft.reporting_nature}
                  onChange={(v) => set("reporting_nature", v)}
                  options={natureCodes.map((n) => ({ value: n.code, label: `${n.code} — ${n.name}` }))}
                  placeholder="—"
                />
              </FormField>
            </FieldGrid>
          ),
        },
        ...(create
          ? []
          : [
              {
                key: "structure",
                title: "Structure de compte",
                content: (
                  <DataTable ariaLabel="Structure de compte" columns={ruleColumns} rows={rules.data ?? []} getRowId={(r) => r.dimension} emptyText={rules.isLoading ? "Chargement…" : "Aucune règle d'axe."} />
                ),
              },
            ]),
      ]}
    />
  );
}
