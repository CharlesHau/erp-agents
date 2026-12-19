import { Field, Text, makeStyles, tokens } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ledgerApi, type DimensionRule } from "../../api/ledger";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { CodeSelect, codeLabel } from "./controls";
import { RULE_CODES, ruleAbbreviation, ruleLabel } from "./rules";
import { useChartSelection } from "./useChartSelection";

interface Row {
  number: string;
  name: string;
  rules: Map<string, DimensionRule>;
}

const useStyles = makeStyles({
  legend: { display: "flex", flexWrap: "wrap", gap: "16px", color: tokens.colorNeutralForeground2 },
});

/** Texte d'une cellule : règle abrégée, suivie de la valeur imposée ou par défaut. */
function cellText(r: DimensionRule | undefined): string {
  if (!r) return "";
  const target = r.value ?? r.default_value;
  return `${ruleAbbreviation(r.rule)}${target ? ` ${target}` : ""}`;
}

/** Règles d'axes : matrice comptes × dimensions du plan (clic sur une ligne : structure du compte). */
export function RuleMatrixPage() {
  const styles = useStyles();
  const navigate = useNavigate();
  const { chart, setChart, charts } = useChartSelection();
  const [rule, setRule] = useState("");
  const dims = useQuery({ queryKey: ["dimensions"], queryFn: ledgerApi.listDimensions });
  const accounts = useQuery({ queryKey: ["accounts", chart], queryFn: () => ledgerApi.listAccounts(chart), enabled: chart !== "" });
  const rules = useQuery({ queryKey: ["chart-rules", chart], queryFn: () => ledgerApi.listChartRules(chart), enabled: chart !== "" });

  const rows = useMemo<Row[]>(() => {
    const byAccount = new Map<string, Map<string, DimensionRule>>();
    for (const r of rules.data ?? []) {
      const m = byAccount.get(r.account_number) ?? new Map<string, DimensionRule>();
      m.set(r.dimension, r);
      byAccount.set(r.account_number, m);
    }
    return (accounts.data ?? [])
      .map((a) => ({ number: a.account_number, name: a.name, rules: byAccount.get(a.account_number) ?? new Map() }))
      .filter((r) => !rule || [...r.rules.values()].some((x) => x.rule === rule));
  }, [accounts.data, rules.data, rule]);

  const columns = useMemo<ColumnDef<Row>[]>(
    () => [
      { id: "number", header: "Compte", type: "code", accessor: (r) => r.number, width: 100 },
      { id: "name", header: "Libellé", accessor: (r) => r.name, width: 280 },
      ...(dims.data ?? []).map<ColumnDef<Row>>((d) => ({
        id: `dim-${d.code}`,
        header: d.code,
        accessor: (r) => cellText(r.rules.get(d.code)),
        width: 120,
        renderCell: (r, f) => {
          const x = r.rules.get(d.code);
          return <span title={x ? `${d.code} : ${ruleLabel(x.rule)}${x.is_editable ? "" : " (non modifiable)"}` : undefined}>{f}</span>;
        },
      })),
    ],
    [dims.data],
  );

  return (
    <ListPage
      title="Règles d'axes"
      subtitle={chart ? `Plan ${chart}` : undefined}
      columns={columns}
      rows={chart ? rows : []}
      loading={accounts.isLoading || rules.isLoading || dims.isLoading}
      error={accounts.error ?? rules.error ?? dims.error}
      getRowId={(r) => r.number}
      onRowClick={(r) => navigate(`/gl/comptes-principaux/${encodeURIComponent(chart)}/${encodeURIComponent(r.number)}`)}
      onRefresh={() => {
        void accounts.refetch();
        void rules.refetch();
      }}
      filterPlaceholder="Filtrer les comptes…"
      filters={
        <>
          <Field label="Plan de comptes">
            <CodeSelect ariaLabel="Plan de comptes" value={chart} onChange={setChart} options={charts.map((c) => ({ value: c.code, label: codeLabel(c.code, c.name) }))} />
          </Field>
          <Field label="Règle">
            <CodeSelect
              ariaLabel="Règle"
              value={rule}
              onChange={setRule}
              placeholder="Toutes"
              options={RULE_CODES.map((c) => ({ value: c, label: `${ruleAbbreviation(c)} — ${ruleLabel(c)}` }))}
            />
          </Field>
        </>
      }
      footer={
        <div className={styles.legend} aria-label="Légende">
          <Text weight="semibold">Légende :</Text>
          {RULE_CODES.map((c) => (
            <Text key={c}>
              <b>{ruleAbbreviation(c)}</b> {ruleLabel(c)}
            </Text>
          ))}
          <Text>Un code après la règle indique la valeur imposée ou par défaut.</Text>
        </div>
      }
    />
  );
}
