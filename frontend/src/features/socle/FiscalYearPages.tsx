import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { foundationApi, type FiscalYearDetail } from "../../api/foundation";
import { DataTable, type ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";
import { CodeSelect } from "../parametrage/controls";

export const PERIOD_STATUSES = [
  { value: "OPEN", label: "Ouverte" },
  { value: "ON_HOLD", label: "En attente" },
  { value: "CLOSED", label: "Clôturée" },
];

const LABELS = { start_date: "Date de début", name: "Nom", initial_status: "Statut initial des périodes" };

type Period = FiscalYearDetail["periods"][number];
const periodColumns: ColumnDef<Period>[] = [
  { id: "number", header: "N°", type: "integer", accessor: (r) => r.number, width: 70 },
  { id: "name", header: "Période", accessor: (r) => r.name, width: 180 },
  { id: "type", header: "Type", accessor: (r) => r.period_type, width: 120 },
  { id: "start", header: "Début", type: "date", accessor: (r) => r.start_date, width: 120 },
  { id: "end", header: "Fin", type: "date", accessor: (r) => r.end_date, width: 120 },
];

/** Exercice d'un calendrier et ses périodes (lecture seule). */
export function FiscalYearDetailPage() {
  const { code = "", name = "" } = useParams();
  const query = useQuery({ queryKey: ["fiscal-year", code, name], queryFn: () => foundationApi.getFiscalYear(code, name) });
  const year = query.data;
  return (
    <DetailPage
      title={`Exercice ${name} — calendrier ${code}`}
      crumb={`Exercice ${name}`}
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
              <FormField label="Calendrier" name="calendar" type="code" readOnly value={year?.calendar} />
              <FormField label="Exercice" name="name" type="code" readOnly value={year?.name} />
              <FormField label="Début" name="start_date" type="date" readOnly value={year?.start_date} />
              <FormField label="Fin" name="end_date" type="date" readOnly value={year?.end_date} />
            </FieldGrid>
          ),
        },
        {
          key: "periods",
          title: "Périodes",
          content: <DataTable ariaLabel="Périodes" columns={periodColumns} rows={year?.periods ?? []} getRowId={(r) => String(r.number)} />,
        },
      ]}
    />
  );
}

/** Création d'un exercice : l'API génère les périodes à partir de la date de début. */
export function FiscalYearCreatePage() {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [draft, setDraft] = useState({ start_date: "", name: "", initial_status: "OPEN" });
  const save = useMutation({
    mutationFn: () =>
      foundationApi.createFiscalYear(code, {
        start_date: draft.start_date,
        name: draft.name || undefined,
        initial_status: draft.initial_status,
      }),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["fiscal-years", code] });
      await client.invalidateQueries({ queryKey: ["period-statuses"] });
      notify.success(`Exercice ${saved.name} créé.`);
      navigate(`/socle/calendriers/${encodeURIComponent(code)}/exercices/${encodeURIComponent(saved.name)}`);
    },
  });
  const mode: DetailMode = "create";
  return (
    <DetailPage
      title={`Nouvel exercice — calendrier ${code}`}
      crumb="Nouvel exercice"
      mode={mode}
      error={save.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      onSave={() => save.mutate()}
      onCancel={() => navigate(`/socle/calendriers/${encodeURIComponent(code)}`)}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.start_date} name="start_date" required error={save.error}>
                <Input type="date" aria-label={LABELS.start_date} value={draft.start_date} onChange={(_, d) => setDraft({ ...draft, start_date: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" error={save.error} hint="Facultatif : l'API en propose un.">
                <Input aria-label={LABELS.name} value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              <FormField label={LABELS.initial_status} name="initial_status" error={save.error}>
                <CodeSelect
                  ariaLabel={LABELS.initial_status}
                  value={draft.initial_status}
                  onChange={(v) => setDraft({ ...draft, initial_status: v })}
                  options={PERIOD_STATUSES}
                />
              </FormField>
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
