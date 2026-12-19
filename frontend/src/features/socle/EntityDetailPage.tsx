import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { foundationApi } from "../../api/foundation";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";
import { BoolBox } from "../parametrage/controls";
import { CurrencySelect } from "./CurrencySelect";

const LABELS = {
  code: "Code",
  name: "Nom",
  country_code: "Pays",
  accounting_currency: "Devise comptable",
  is_active: "Active",
};

/** Détail d'une entité juridique ; la devise comptable n'est choisie qu'à la création. */
export function EntityDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ code: "", name: "", country_code: "", accounting_currency: "", is_active: true });
  const query = useQuery({ queryKey: ["legal-entity", code], queryFn: () => foundationApi.getLegalEntity(code), enabled: !create });
  const entity = query.data;

  const save = useMutation({
    mutationFn: () =>
      create
        ? foundationApi.createLegalEntity(draft)
        : foundationApi.patchLegalEntity(code, { name: draft.name, country_code: draft.country_code, is_active: draft.is_active }),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["legal-entities"] });
      client.setQueryData(["legal-entity", saved.code], saved);
      notify.success(create ? `Entité ${saved.code} créée.` : `Entité ${saved.code} enregistrée.`);
      setEditing(false);
      if (create) navigate(`/socle/entites/${encodeURIComponent(saved.code)}`);
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  return (
    <DetailPage
      title={create ? "Nouvelle entité juridique" : entity ? `${entity.code} — ${entity.name}` : code}
      crumb={create ? "Nouvelle entité" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={save.error ?? query.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!entity}
      onEdit={() => {
        if (!entity) return;
        save.reset();
        setDraft({ ...entity });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate("/socle/entites");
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
              <FormField label={LABELS.code} name="code" type="code" required error={save.error} readOnly={mode !== "create"} value={entity?.code}>
                <Input value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" required error={save.error} readOnly={readOnly} value={entity?.name}>
                <Input value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              <FormField label={LABELS.country_code} name="country_code" type="code" required error={save.error} readOnly={readOnly} value={entity?.country_code}>
                <Input value={draft.country_code} maxLength={2} onChange={(_, d) => setDraft({ ...draft, country_code: d.value })} />
              </FormField>
              <FormField
                label={LABELS.accounting_currency}
                name="accounting_currency"
                type="code"
                required
                error={save.error}
                readOnly={mode !== "create"}
                value={entity?.accounting_currency}
                hint="Non modifiable après création."
              >
                <CurrencySelect
                  value={draft.accounting_currency}
                  onChange={(v) => setDraft({ ...draft, accounting_currency: v })}
                  ariaLabel={LABELS.accounting_currency}
                />
              </FormField>
              <FormField label={LABELS.is_active} name="is_active" type="boolean" error={save.error} readOnly={readOnly} value={entity?.is_active}>
                <BoolBox label={LABELS.is_active} checked={draft.is_active} onChange={(v) => setDraft({ ...draft, is_active: v })} />
              </FormField>
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
