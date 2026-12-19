import { Input } from "@fluentui/react-components";
import { ListRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ledgerApi, type Chart } from "../../api/ledger";
import type { ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";

const columns: ColumnDef<Chart>[] = [
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 140 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 320 },
  { id: "count", header: "Comptes principaux", type: "integer", accessor: (r) => r.account_count, width: 170 },
];

export function ChartListPage() {
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["charts"], queryFn: ledgerApi.listCharts });
  return (
    <ListPage
      title="Plans de comptes"
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/gl/plans-de-comptes/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/gl/plans-de-comptes/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les plans…"
    />
  );
}

const LABELS = { code: "Code", name: "Nom", account_count: "Comptes principaux" };

/** Plan de comptes : lecture, création ; la liste des comptes s'ouvre depuis le volet d'actions. */
export function ChartDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [draft, setDraft] = useState({ code: "", name: "" });
  const query = useQuery({ queryKey: ["chart", code], queryFn: () => ledgerApi.getChart(code), enabled: !create });
  const chart = query.data;
  const save = useMutation({
    mutationFn: () => ledgerApi.createChart(draft),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["charts"] });
      notify.success(`Plan de comptes ${saved.code} créé.`);
      navigate(`/gl/plans-de-comptes/${encodeURIComponent(saved.code)}`);
    },
  });
  const mode: DetailMode = create ? "create" : "view";
  return (
    <DetailPage
      title={create ? "Nouveau plan de comptes" : chart ? `${chart.code} — ${chart.name}` : code}
      crumb={create ? "Nouveau plan" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={save.error ?? query.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      onSave={() => save.mutate()}
      onCancel={() => navigate("/gl/plans-de-comptes")}
      onRefresh={() => void query.refetch()}
      fieldLabels={LABELS}
      actions={
        create
          ? []
          : [{ key: "accounts", label: "Comptes principaux", icon: <ListRegular />, onClick: () => navigate(`/gl/comptes-principaux?chart=${encodeURIComponent(code)}`) }]
      }
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.code} name="code" type="code" required error={save.error} readOnly={!create} value={chart?.code}>
                <Input value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" required error={save.error} readOnly={!create} value={chart?.name}>
                <Input value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              {create ? null : <FormField label={LABELS.account_count} name="account_count" type="integer" readOnly value={chart?.account_count} />}
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
