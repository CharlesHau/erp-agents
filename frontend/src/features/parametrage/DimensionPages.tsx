import { Checkbox, Field, Input, Text, Textarea, makeStyles } from "@fluentui/react-components";
import { AddRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../../api/errors";
import { foundationApi } from "../../api/foundation";
import { ledgerApi, type Dimension, type DimensionValue } from "../../api/ledger";
import { type ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";
import { BoolBox, CodeSelect } from "./controls";

const dimensionColumns: ColumnDef<Dimension>[] = [
  { id: "order", header: "Ordre", type: "integer", accessor: (r) => r.display_order, width: 80 },
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 180 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 260 },
  { id: "count", header: "Valeurs", type: "integer", accessor: (r) => r.value_count, width: 100 },
];

export function DimensionListPage() {
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["dimensions"], queryFn: ledgerApi.listDimensions });
  return (
    <ListPage
      title="Dimensions financières"
      columns={dimensionColumns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/gl/dimensions/${encodeURIComponent(r.code)}`)}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les dimensions…"
    />
  );
}

const entitiesText = (v: DimensionValue) => (v.legal_entities.length === 0 ? "Toutes" : v.legal_entities.join(", "));

const valueColumns: ColumnDef<DimensionValue>[] = [
  { id: "value", header: "Valeur", type: "code", accessor: (r) => r.value, width: 120 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 300 },
  { id: "active", header: "Active", type: "boolean", accessor: (r) => r.is_active, width: 80 },
  { id: "header", header: "En-tête", type: "boolean", accessor: (r) => r.is_header, width: 90 },
  { id: "default", header: "Par défaut", type: "boolean", accessor: (r) => r.is_default, width: 100 },
  { id: "derived", header: "Valeur dérivée", type: "code", accessor: (r) => r.derived_value, width: 130 },
  { id: "entities", header: "Entités autorisées", accessor: entitiesText, width: 200 },
];

/** Dimension : liste de ses valeurs (clic : détail de la valeur). */
export function DimensionDetailPage() {
  const { dimension = "" } = useParams();
  const navigate = useNavigate();
  const [status, setStatus] = useState<"" | "true" | "false">("");
  const dims = useQuery({ queryKey: ["dimensions"], queryFn: ledgerApi.listDimensions });
  const query = useQuery({
    queryKey: ["dimension-values", dimension, status],
    queryFn: () => ledgerApi.listValues(dimension, status === "" ? undefined : status === "true"),
  });
  const dim = dims.data?.find((d) => d.code === dimension);
  const base = `/gl/dimensions/${encodeURIComponent(dimension)}`;
  return (
    <ListPage
      title={dim ? `${dim.code} — ${dim.name}` : dimension}
      subtitle="Valeurs de la dimension"
      columns={valueColumns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.value}
      onRowClick={(r) => navigate(`${base}/valeurs/${encodeURIComponent(r.value)}`)}
      onNew={() => navigate(`${base}/valeurs/nouveau`)}
      newLabel="Nouvelle valeur"
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les valeurs…"
      filters={
        <Field label="Statut">
          <CodeSelect
            ariaLabel="Statut des valeurs"
            value={status}
            onChange={(v) => setStatus(v as "" | "true" | "false")}
            placeholder="Toutes"
            options={[
              { value: "true", label: "Actives" },
              { value: "false", label: "Inactives" },
            ]}
          />
        </Field>
      }
    />
  );
}

const LABELS = {
  value: "Valeur",
  name: "Nom",
  is_active: "Active",
  is_header: "En-tête",
  is_default: "Valeur par défaut de la dimension",
  derived_value: "Valeur dérivée",
  attributes: "Attributs (JSON)",
  legal_entities: "Entités autorisées",
};

const useStyles = makeStyles({
  entities: { display: "flex", flexDirection: "column", gap: "2px" },
});

/** Détail d'une valeur de dimension : nom, activation, attributs et entités autorisées modifiables. */
export function DimensionValuePage({ create = false }: { create?: boolean }) {
  const styles = useStyles();
  const { dimension = "", value = "" } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ value: "", name: "", is_active: true, derived_value: "", attributes: "{}", entities: [] as string[] });
  const query = useQuery({ queryKey: ["dimension-value", dimension, value], queryFn: () => ledgerApi.getValue(dimension, value), enabled: !create });
  const entities = useQuery({ queryKey: ["legal-entities", "list", ""], queryFn: () => foundationApi.listLegalEntities() });
  const v = query.data;
  const base = `/gl/dimensions/${encodeURIComponent(dimension)}`;

  const save = useMutation({
    mutationFn: async (): Promise<DimensionValue> => {
      let attributes: Record<string, unknown> | undefined;
      try {
        const parsed: unknown = draft.attributes.trim() === "" ? {} : JSON.parse(draft.attributes);
        if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("not an object");
        attributes = parsed as Record<string, unknown>;
      } catch {
        throw new ApiError(422, [{ code: "JSON", message: "Les attributs doivent être un objet JSON valide.", field: "attributes" }]);
      }
      if (create) {
        return ledgerApi.createValue(dimension, {
          value: draft.value,
          name: draft.name,
          attributes,
          derived_value: draft.derived_value || null,
          legal_entities: draft.entities.length > 0 ? draft.entities : null,
        });
      }
      if (!v) throw new Error("Valeur non chargée.");
      let result = v;
      if (draft.name !== v.name || draft.is_active !== v.is_active || JSON.stringify(attributes) !== JSON.stringify(v.attributes)) {
        result = await ledgerApi.patchValue(dimension, value, { name: draft.name, is_active: draft.is_active, attributes });
      }
      const before = [...v.legal_entities].sort().join(",");
      if (before !== [...draft.entities].sort().join(",")) {
        result = await ledgerApi.putValueEntities(dimension, value, draft.entities);
      }
      return result;
    },
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["dimension-values", dimension] });
      await client.invalidateQueries({ queryKey: ["dimensions"] });
      client.setQueryData(["dimension-value", dimension, saved.value], saved);
      notify.success(create ? `Valeur ${saved.value} créée.` : `Valeur ${saved.value} enregistrée.`);
      setEditing(false);
      if (create) navigate(`${base}/valeurs/${encodeURIComponent(saved.value)}`);
    },
    // Si le PATCH a réussi mais pas l'affectation des entités, l'affichage doit refléter l'état réel.
    onError: async () => {
      if (!create) await client.invalidateQueries({ queryKey: ["dimension-value", dimension, value] });
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  const toggle = (code: string, on: boolean) =>
    setDraft((d) => ({ ...d, entities: on ? [...d.entities, code] : d.entities.filter((c) => c !== code) }));

  return (
    <DetailPage
      title={create ? `Nouvelle valeur — ${dimension}` : v ? `${v.value} — ${v.name}` : value}
      subtitle={`Dimension ${dimension}`}
      crumb={create ? "Nouvelle valeur" : value}
      mode={mode}
      loading={!create && query.isLoading}
      error={save.error ?? query.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!v}
      onEdit={() => {
        if (!v) return;
        save.reset();
        setDraft({
          value: v.value,
          name: v.name,
          is_active: v.is_active,
          derived_value: v.derived_value ?? "",
          attributes: JSON.stringify(v.attributes, null, 2),
          entities: [...v.legal_entities],
        });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate(base);
        else setEditing(false);
      }}
      onRefresh={() => void query.refetch()}
      actions={create ? [] : [{ key: "new", label: "Nouvelle valeur", icon: <AddRegular />, onClick: () => navigate(`${base}/valeurs/nouveau`) }]}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: "Général",
          content: (
            <FieldGrid>
              <FormField label={LABELS.value} name="value" type="code" required error={save.error} readOnly={!create} value={v?.value}>
                <Input aria-label={LABELS.value} value={draft.value} onChange={(_, d) => setDraft({ ...draft, value: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" required error={save.error} readOnly={readOnly} value={v?.name}>
                <Input aria-label={LABELS.name} value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              {create ? null : (
                <FormField label={LABELS.is_active} name="is_active" type="boolean" error={save.error} readOnly={readOnly} value={v?.is_active}>
                  <BoolBox label={LABELS.is_active} checked={draft.is_active} onChange={(x) => setDraft({ ...draft, is_active: x })} />
                </FormField>
              )}
              {create ? null : <FormField label={LABELS.is_header} name="is_header" type="boolean" readOnly value={v?.is_header} />}
              {create ? null : <FormField label={LABELS.is_default} name="is_default" type="boolean" readOnly value={v?.is_default} />}
              <FormField label={LABELS.derived_value} name="derived_value" type="code" error={save.error} readOnly={!create} value={v?.derived_value} hint="Non modifiable après création.">
                <Input aria-label={LABELS.derived_value} value={draft.derived_value} onChange={(_, d) => setDraft({ ...draft, derived_value: d.value })} />
              </FormField>
            </FieldGrid>
          ),
        },
        {
          key: "attributes",
          title: "Attributs",
          content: (
            <FieldGrid>
              <FormField label={LABELS.attributes} name="attributes" error={save.error}>
                <Textarea
                  aria-label={LABELS.attributes}
                  rows={6}
                  resize="vertical"
                  readOnly={readOnly}
                  value={readOnly ? JSON.stringify(v?.attributes ?? {}, null, 2) : draft.attributes}
                  onChange={(_, d) => setDraft({ ...draft, attributes: d.value })}
                />
              </FormField>
            </FieldGrid>
          ),
        },
        {
          key: "entities",
          title: "Entités autorisées",
          content: (
            <FieldGrid>
              {readOnly ? (
                <FormField label={LABELS.legal_entities} name="legal_entities" readOnly value={v ? entitiesText(v) : undefined} />
              ) : (
                // Pas de FormField ici : un Field Fluent imposerait son identifiant à chaque case à cocher.
                <div className={styles.entities} role="group" aria-label={LABELS.legal_entities}>
                  <Text weight="semibold">{LABELS.legal_entities}</Text>
                  <Text size={200}>Aucune entité cochée : valeur utilisable par toutes les entités.</Text>
                  {(entities.data ?? []).map((e) => (
                    <Checkbox
                      key={e.code}
                      label={`${e.code} — ${e.name}`}
                      checked={draft.entities.includes(e.code)}
                      onChange={(_, d) => toggle(e.code, d.checked === true)}
                    />
                  ))}
                </div>
              )}
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
