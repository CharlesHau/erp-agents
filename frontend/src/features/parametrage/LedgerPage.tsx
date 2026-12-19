import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../../api/errors";
import { foundationApi } from "../../api/foundation";
import { ledgerApi } from "../../api/ledger";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";
import { useEntity } from "../../shell/EntityContext";
import { CodeSelect, codeLabel } from "./controls";

const LABELS = {
  legal_entity: "Entité juridique",
  chart_of_accounts: "Plan de comptes",
  fiscal_calendar: "Calendrier fiscal",
  journal_sequence: "Séquence des journaux",
};

/** Ledger de l'entité courante ; s'il n'existe pas encore, le formulaire permet de le créer. */
export function LedgerPage() {
  const { entity } = useEntity();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ chart_of_accounts: "", fiscal_calendar: "", journal_sequence: "" });
  const query = useQuery({ queryKey: ["ledger", entity], queryFn: () => ledgerApi.getLedger(entity), retry: false });
  const charts = useQuery({ queryKey: ["charts"], queryFn: ledgerApi.listCharts });
  const calendars = useQuery({ queryKey: ["fiscal-calendars"], queryFn: foundationApi.listFiscalCalendars });
  const sequences = useQuery({ queryKey: ["number-sequences", entity], queryFn: () => ledgerApi.listSequences(entity) });
  const ledger = query.data;
  const missing = query.error instanceof ApiError && query.error.status === 404;

  const save = useMutation({
    mutationFn: () =>
      missing
        ? ledgerApi.putLedger(entity, { chart_of_accounts: draft.chart_of_accounts, fiscal_calendar: draft.fiscal_calendar })
        : ledgerApi.patchLedger(entity, draft.journal_sequence || null),
    onSuccess: async (saved) => {
      client.setQueryData(["ledger", entity], saved);
      await client.invalidateQueries({ queryKey: ["ledger", entity] });
      notify.success(`Ledger de l'entité ${entity} enregistré.`);
      setEditing(false);
    },
  });

  const create = missing;
  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  return (
    <DetailPage
      title="Ledger"
      subtitle={`Entité ${entity}`}
      crumb="Ledger"
      mode={mode}
      loading={query.isLoading}
      error={save.error ?? (missing ? null : query.error)}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!ledger}
      onEdit={() => {
        if (!ledger) return;
        save.reset();
        setDraft({ chart_of_accounts: ledger.chart_of_accounts, fiscal_calendar: ledger.fiscal_calendar, journal_sequence: ledger.journal_sequence ?? "" });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) setDraft({ chart_of_accounts: "", fiscal_calendar: "", journal_sequence: "" });
        else setEditing(false);
      }}
      onRefresh={() => void query.refetch()}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: create ? "Création du ledger (aucun ledger pour cette entité)" : "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.legal_entity} name="legal_entity" type="code" readOnly value={entity} />
              <FormField label={LABELS.chart_of_accounts} name="chart_of_accounts" type="code" required error={save.error} readOnly={!create} value={ledger?.chart_of_accounts} hint="Non modifiable après création.">
                <CodeSelect
                  ariaLabel={LABELS.chart_of_accounts}
                  value={draft.chart_of_accounts}
                  onChange={(v) => setDraft({ ...draft, chart_of_accounts: v })}
                  placeholder="—"
                  options={(charts.data ?? []).map((c) => ({ value: c.code, label: codeLabel(c.code, c.name) }))}
                />
              </FormField>
              <FormField label={LABELS.fiscal_calendar} name="fiscal_calendar" type="code" required error={save.error} readOnly={!create} value={ledger?.fiscal_calendar} hint="Non modifiable après création.">
                <CodeSelect
                  ariaLabel={LABELS.fiscal_calendar}
                  value={draft.fiscal_calendar}
                  onChange={(v) => setDraft({ ...draft, fiscal_calendar: v })}
                  placeholder="—"
                  options={(calendars.data ?? []).map((c) => ({ value: c.code, label: codeLabel(c.code, c.name) }))}
                />
              </FormField>
              {create ? null : (
                <FormField label={LABELS.journal_sequence} name="journal_sequence" type="code" error={save.error} readOnly={readOnly} value={ledger?.journal_sequence}>
                  <CodeSelect
                    ariaLabel={LABELS.journal_sequence}
                    value={draft.journal_sequence}
                    onChange={(v) => setDraft({ ...draft, journal_sequence: v })}
                    placeholder="— Aucune"
                    options={(sequences.data ?? []).map((s) => ({ value: s.code, label: codeLabel(s.code, s.name) }))}
                  />
                </FormField>
              )}
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
