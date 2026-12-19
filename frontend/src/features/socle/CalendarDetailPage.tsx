import { Input } from "@fluentui/react-components";
import { AddRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { foundationApi, type FiscalYear } from "../../api/foundation";
import { DataTable, type ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";

const LABELS = { code: "Code", name: "Nom" };

const yearColumns: ColumnDef<FiscalYear>[] = [
  { id: "name", header: "Exercice", type: "code", accessor: (r) => r.name, width: 140 },
  { id: "start", header: "Début", type: "date", accessor: (r) => r.start_date, width: 130 },
  { id: "end", header: "Fin", type: "date", accessor: (r) => r.end_date, width: 130 },
];

/** Détail d'un calendrier fiscal : exercices (ouverture d'un exercice pour ses périodes) et création. */
export function CalendarDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [draft, setDraft] = useState({ code: "", name: "" });
  const query = useQuery({ queryKey: ["fiscal-calendar", code], queryFn: () => foundationApi.getFiscalCalendar(code), enabled: !create });
  const years = useQuery({ queryKey: ["fiscal-years", code], queryFn: () => foundationApi.listFiscalYears(code), enabled: !create });
  const calendar = query.data;

  const save = useMutation({
    mutationFn: () => foundationApi.createFiscalCalendar(draft),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["fiscal-calendars"] });
      notify.success(`Calendrier ${saved.code} créé.`);
      navigate(`/socle/calendriers/${encodeURIComponent(saved.code)}`);
    },
  });

  const mode: DetailMode = create ? "create" : "view";
  const base = `/socle/calendriers/${encodeURIComponent(code)}`;
  return (
    <DetailPage
      title={create ? "Nouveau calendrier fiscal" : calendar ? `${calendar.code} — ${calendar.name}` : code}
      crumb={create ? "Nouveau calendrier" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={save.error ?? query.error ?? years.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      onSave={() => save.mutate()}
      onCancel={() => navigate("/socle/calendriers")}
      onRefresh={() => {
        void query.refetch();
        void years.refetch();
      }}
      fieldLabels={LABELS}
      actions={
        create
          ? []
          : [{ key: "new-year", label: "Nouvel exercice", icon: <AddRegular />, primary: true, onClick: () => navigate(`${base}/exercices/nouveau`) }]
      }
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.code} name="code" type="code" required error={save.error} readOnly={!create} value={calendar?.code}>
                <Input value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" required error={save.error} readOnly={!create} value={calendar?.name}>
                <Input value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
            </FieldGrid>
          ),
        },
        ...(create
          ? []
          : [
              {
                key: "years",
                title: "Exercices",
                content: (
                  <DataTable
                    ariaLabel="Exercices"
                    columns={yearColumns}
                    rows={years.data ?? []}
                    getRowId={(r) => r.name}
                    onRowClick={(r) => navigate(`${base}/exercices/${encodeURIComponent(r.name)}`)}
                    emptyText={years.isLoading ? "Chargement…" : "Aucun exercice."}
                  />
                ),
              },
            ]),
      ]}
    />
  );
}
