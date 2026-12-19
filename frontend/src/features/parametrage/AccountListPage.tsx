import { Field } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ledgerApi, type MainAccount } from "../../api/ledger";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { CodeSelect, codeLabel } from "./controls";
import { useChartSelection } from "./useChartSelection";

const columns: ColumnDef<MainAccount>[] = [
  { id: "number", header: "Compte", type: "code", accessor: (r) => r.account_number, width: 100 },
  { id: "name", header: "Libellé", accessor: (r) => r.name, width: 340 },
  { id: "class", header: "Classe", type: "code", accessor: (r) => r.account_class, width: 70 },
  { id: "type", header: "Type", accessor: (r) => r.account_type, width: 130 },
  { id: "nature", header: "Nature", type: "code", accessor: (r) => r.reporting_nature, width: 90 },
  { id: "manual", header: "Saisie manuelle", type: "boolean", accessor: (r) => r.allow_manual_entry, width: 130 },
  { id: "control", header: "Collectif", type: "boolean", accessor: (r) => r.is_control_account, width: 90 },
  { id: "bank", header: "Banque", type: "boolean", accessor: (r) => r.is_bank, width: 80 },
  { id: "asset", header: "Immo.", type: "boolean", accessor: (r) => r.is_fixed_asset, width: 80 },
  { id: "active", header: "Actif", type: "boolean", accessor: (r) => r.is_active, width: 70 },
];

const INDICATORS: { value: string; label: string; test: (a: MainAccount) => boolean }[] = [
  { value: "manual", label: "Saisie manuelle autorisée", test: (a) => a.allow_manual_entry },
  { value: "nomanual", label: "Saisie manuelle interdite", test: (a) => !a.allow_manual_entry },
  { value: "control", label: "Compte collectif", test: (a) => a.is_control_account },
  { value: "bank", label: "Compte bancaire", test: (a) => a.is_bank },
  { value: "asset", label: "Immobilisation", test: (a) => a.is_fixed_asset },
  { value: "reversal", label: "Date d'extourne requise", test: (a) => a.requires_reversal_date },
  { value: "zero", label: "Soldé à la clôture", test: (a) => a.must_be_zero_at_closing },
  { value: "stat", label: "Statistique", test: (a) => a.is_statistical },
  { value: "inactive", label: "Inactif", test: (a) => !a.is_active },
];

const uniq = (values: (string | null)[]) => [...new Set(values.filter((v): v is string => !!v))].sort();

/** Comptes principaux d'un plan : liste dense, filtres classe / type / nature / indicateur. */
export function AccountListPage() {
  const navigate = useNavigate();
  const { chart, setChart, charts } = useChartSelection();
  const [cls, setCls] = useState("");
  const [type, setType] = useState("");
  const [nature, setNature] = useState("");
  const [indicator, setIndicator] = useState("");
  const query = useQuery({ queryKey: ["accounts", chart], queryFn: () => ledgerApi.listAccounts(chart), enabled: chart !== "" });
  const all = query.data;

  const rows = useMemo(() => {
    const test = INDICATORS.find((i) => i.value === indicator)?.test;
    return all?.filter(
      (a) =>
        (!cls || a.account_class === cls) &&
        (!type || a.account_type === type) &&
        (!nature || a.reporting_nature === nature) &&
        (!test || test(a)),
    );
  }, [all, cls, type, nature, indicator]);

  const classes = useMemo(() => uniq((all ?? []).map((a) => a.account_class)), [all]);
  const types = useMemo(() => uniq((all ?? []).map((a) => a.account_type)), [all]);
  const natures = useMemo(() => uniq((all ?? []).map((a) => a.reporting_nature)), [all]);
  const enc = encodeURIComponent(chart);

  return (
    <ListPage
      title="Comptes principaux"
      subtitle={chart ? `Plan ${chart}` : undefined}
      columns={columns}
      rows={chart ? rows : []}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.account_number}
      onRowClick={(r) => navigate(`/gl/comptes-principaux/${enc}/${encodeURIComponent(r.account_number)}`)}
      onNew={chart ? () => navigate(`/gl/comptes-principaux/${enc}/nouveau`) : undefined}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les comptes…"
      filters={
        <>
          <Field label="Plan de comptes">
            <CodeSelect ariaLabel="Plan de comptes" value={chart} onChange={setChart} options={charts.map((c) => ({ value: c.code, label: codeLabel(c.code, c.name) }))} />
          </Field>
          <Field label="Classe">
            <CodeSelect ariaLabel="Classe" value={cls} onChange={setCls} placeholder="Toutes" options={classes.map((c) => ({ value: c, label: c }))} />
          </Field>
          <Field label="Type">
            <CodeSelect ariaLabel="Type de compte" value={type} onChange={setType} placeholder="Tous" options={types.map((c) => ({ value: c, label: c }))} />
          </Field>
          <Field label="Nature">
            <CodeSelect ariaLabel="Nature de reporting" value={nature} onChange={setNature} placeholder="Toutes" options={natures.map((c) => ({ value: c, label: c }))} />
          </Field>
          <Field label="Indicateur">
            <CodeSelect ariaLabel="Indicateur" value={indicator} onChange={setIndicator} placeholder="Tous" options={INDICATORS.map((i) => ({ value: i.value, label: i.label }))} />
          </Field>
        </>
      }
    />
  );
}
