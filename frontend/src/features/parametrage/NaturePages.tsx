import { Field, Spinner, Text, Tree, TreeItem, TreeItemLayout, makeStyles, tokens } from "@fluentui/react-components";
import { ArrowClockwiseRegular } from "@fluentui/react-icons";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { ledgerApi } from "../../api/ledger";
import { ActionBar } from "../../components/ActionBar";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import type { ColumnDef } from "../../components/DataTable";
import { DataTable } from "../../components/DataTable";
import { DetailPage, FieldGrid } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { PageHeader } from "../../components/PageHeader";
import { CodeSelect, codeLabel } from "./controls";
import { useChartSelection } from "./useChartSelection";

const useStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "flex", flexDirection: "column", gap: "8px" },
  tree: { backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}`, padding: "8px" },
  code: { fontFamily: tokens.fontFamilyMonospace, marginRight: "8px" },
  muted: { color: tokens.colorNeutralForeground3 },
});

/** Natures de reporting : arborescence en-tête → détail (clic : détail de la nature). */
export function NatureListPage() {
  const styles = useStyles();
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["natures"], queryFn: ledgerApi.listNatures });
  const open = (code: string) => navigate(`/gl/natures/${encodeURIComponent(code)}`);
  return (
    <>
      <PageHeader title="Natures de reporting" />
      <ActionBar actions={[{ key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: () => void query.refetch() }]} />
      <div className={styles.body}>
        <ApiErrorBar error={query.error} />
        {query.isLoading ? <Spinner label="Chargement…" /> : null}
        {query.data ? (
          <div className={styles.tree}>
            <Tree aria-label="Natures de reporting" defaultOpenItems={query.data.filter((n) => n.is_header).map((n) => n.code)}>
              {query.data.map((n) =>
                n.children.length > 0 || n.is_header ? (
                  <TreeItem key={n.code} itemType="branch" value={n.code}>
                    <TreeItemLayout onClick={() => open(n.code)}>
                      <span className={styles.code}>{n.code}</span>
                      {n.name}
                    </TreeItemLayout>
                    <Tree>
                      {n.children.map((c) => (
                        <TreeItem key={c.code} itemType="leaf" value={c.code}>
                          <TreeItemLayout onClick={() => open(c.code)}>
                            <span className={styles.code}>{c.code}</span>
                            {c.name}
                            {c.excluded_from_financial_statements ? <span className={styles.muted}> (exclue des états)</span> : null}
                          </TreeItemLayout>
                        </TreeItem>
                      ))}
                    </Tree>
                  </TreeItem>
                ) : (
                  <TreeItem key={n.code} itemType="leaf" value={n.code}>
                    <TreeItemLayout onClick={() => open(n.code)}>
                      <span className={styles.code}>{n.code}</span>
                      {n.name}
                    </TreeItemLayout>
                  </TreeItem>
                ),
              )}
            </Tree>
          </div>
        ) : null}
        <Text className={styles.muted}>Cliquez sur une nature pour afficher son détail et les comptes qui lui sont rattachés.</Text>
      </div>
    </>
  );
}

const accountColumns: ColumnDef<{ account_number: string; name: string; account_type: string }>[] = [
  { id: "number", header: "Compte", type: "code", accessor: (r) => r.account_number, width: 110 },
  { id: "name", header: "Libellé", accessor: (r) => r.name, width: 360 },
  { id: "type", header: "Type", accessor: (r) => r.account_type, width: 140 },
];

/** Détail d'une nature de reporting (lecture seule) et comptes rattachés pour le plan choisi. */
export function NatureDetailPage() {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const { chart, setChart, charts } = useChartSelection();
  const query = useQuery({ queryKey: ["nature", code, chart], queryFn: () => ledgerApi.getNature(code, chart || undefined) });
  const n = query.data;
  return (
    <DetailPage
      title={n ? `${n.code} — ${n.name}` : code}
      crumb={code}
      mode="view"
      loading={query.isLoading}
      error={query.error}
      onRefresh={() => void query.refetch()}
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label="Code" name="code" type="code" readOnly value={n?.code} />
              <FormField label="Libellé" name="name" readOnly value={n?.name} />
              <FormField label="En-tête" name="is_header" type="boolean" readOnly value={n?.is_header} />
              <FormField label="Nature parente" name="parent" type="code" readOnly value={n?.parent} />
              <FormField label="Exclue des états financiers" name="excluded_from_financial_statements" type="boolean" readOnly value={n?.excluded_from_financial_statements} />
            </FieldGrid>
          ),
        },
        {
          key: "accounts",
          title: "Comptes rattachés",
          content: (
            <>
              <Field label="Plan de comptes" style={{ maxWidth: 320, marginBottom: 8 }}>
                <CodeSelect ariaLabel="Plan de comptes" value={chart} onChange={setChart} options={charts.map((c) => ({ value: c.code, label: codeLabel(c.code, c.name) }))} />
              </Field>
              <DataTable
                ariaLabel="Comptes rattachés"
                columns={accountColumns}
                rows={n?.main_accounts ?? []}
                getRowId={(r) => r.account_number}
                onRowClick={(r) => navigate(`/gl/comptes-principaux/${encodeURIComponent(chart)}/${encodeURIComponent(r.account_number)}`)}
                emptyText="Aucun compte rattaché dans ce plan."
              />
            </>
          ),
        },
      ]}
    />
  );
}
