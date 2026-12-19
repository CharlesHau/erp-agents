import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { foundationApi } from "../../api/foundation";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";

const LABELS = { code: "Code", name: "Libellé", decimals: "Décimales" };

/** Détail d'une devise ; `create` affiche le formulaire de création. Seul le libellé est modifiable. */
export function CurrencyDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ code: "", name: "", decimals: "2" });
  const query = useQuery({
    queryKey: ["currency", code],
    queryFn: () => foundationApi.getCurrency(code),
    enabled: !create,
  });
  const currency = query.data;

  const save = useMutation({
    mutationFn: async () => {
      if (create) {
        return foundationApi.createCurrency({ code: draft.code, name: draft.name, decimals: Number(draft.decimals) });
      }
      return foundationApi.patchCurrency(code, { name: draft.name });
    },
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["currencies"] });
      client.setQueryData(["currency", saved.code], saved);
      notify.success(create ? `Devise ${saved.code} créée.` : `Devise ${saved.code} enregistrée.`);
      setEditing(false);
      if (create) navigate(`/socle/devises/${encodeURIComponent(saved.code)}`);
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  const error = save.error ?? query.error;

  return (
    <DetailPage
      title={create ? "Nouvelle devise" : currency ? `${currency.code} — ${currency.name}` : code}
      crumb={create ? "Nouvelle devise" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!currency}
      onEdit={() => {
        if (!currency) return;
        save.reset();
        setDraft({ code: currency.code, name: currency.name, decimals: String(currency.decimals) });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate("/socle/devises");
        else setEditing(false);
      }}
      onRefresh={() => void query.refetch()}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.code} name="code" type="code" error={save.error} required readOnly={mode !== "create"} value={currency?.code}>
                <Input value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} maxLength={3} />
              </FormField>
              <FormField label={LABELS.name} name="name" error={save.error} required readOnly={readOnly} value={currency?.name}>
                <Input value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              <FormField
                label={LABELS.decimals}
                name="decimals"
                type="integer"
                error={save.error}
                readOnly={mode !== "create"}
                value={currency?.decimals}
                hint="Non modifiable après création."
              >
                <Input type="number" value={draft.decimals} onChange={(_, d) => setDraft({ ...draft, decimals: d.value })} />
              </FormField>
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
