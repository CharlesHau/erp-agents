import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ledgerApi, type NumberSequence } from "../../api/ledger";
import type { ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";
import { useEntity } from "../../shell/EntityContext";
import { BoolBox } from "./controls";

const columns: ColumnDef<NumberSequence>[] = [
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 140 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 260 },
  { id: "prefix", header: "Préfixe", type: "code", accessor: (r) => r.prefix, width: 100 },
  { id: "padding", header: "Longueur", type: "integer", accessor: (r) => r.padding, width: 90 },
  { id: "next", header: "Prochain n°", type: "integer", accessor: (r) => r.next_number, width: 110 },
  { id: "preview", header: "Aperçu", type: "code", accessor: (r) => r.preview, width: 150 },
  { id: "continuous", header: "Continue", type: "boolean", accessor: (r) => r.is_continuous, width: 90 },
  { id: "active", header: "Active", type: "boolean", accessor: (r) => r.is_active, width: 80 },
];

export function SequenceListPage() {
  const navigate = useNavigate();
  const { entity } = useEntity();
  const query = useQuery({ queryKey: ["number-sequences", entity], queryFn: () => ledgerApi.listSequences(entity) });
  return (
    <ListPage
      title="Séquences de numérotation"
      subtitle={`Entité ${entity}`}
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/gl/sequences/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/gl/sequences/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les séquences…"
    />
  );
}

const LABELS = {
  code: "Code",
  name: "Nom",
  prefix: "Préfixe",
  padding: "Longueur du numéro",
  next_number: "Prochain numéro",
  last_allocated: "Dernier numéro attribué",
  preview: "Aperçu du prochain numéro",
  is_continuous: "Numérotation continue",
  is_active: "Active",
};

const EMPTY = { code: "", name: "", prefix: "", padding: "6", next_number: "1", is_active: true, is_continuous: true };

/** Détail d'une séquence de numérotation de l'entité courante. */
export function SequenceDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const { entity } = useEntity();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(EMPTY);
  const query = useQuery({ queryKey: ["number-sequence", entity, code], queryFn: () => ledgerApi.getSequence(entity, code), enabled: !create });
  const s = query.data;

  const save = useMutation({
    mutationFn: () => {
      const body = {
        name: draft.name,
        prefix: draft.prefix,
        padding: Number(draft.padding),
        next_number: Number(draft.next_number),
        is_active: draft.is_active,
        is_continuous: draft.is_continuous,
      };
      return create ? ledgerApi.createSequence(entity, { code: draft.code, ...body }) : ledgerApi.patchSequence(entity, code, body);
    },
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["number-sequences", entity] });
      client.setQueryData(["number-sequence", entity, saved.code], saved);
      notify.success(create ? `Séquence ${saved.code} créée.` : `Séquence ${saved.code} enregistrée.`);
      setEditing(false);
      if (create) navigate(`/gl/sequences/${encodeURIComponent(saved.code)}`);
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  const err = save.error;
  return (
    <DetailPage
      title={create ? "Nouvelle séquence de numérotation" : s ? `${s.code} — ${s.name}` : code}
      subtitle={`Entité ${entity}`}
      crumb={create ? "Nouvelle séquence" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={err ?? query.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!s}
      onEdit={() => {
        if (!s) return;
        save.reset();
        setDraft({ code: s.code, name: s.name, prefix: s.prefix, padding: String(s.padding), next_number: String(s.next_number), is_active: s.is_active, is_continuous: s.is_continuous });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate("/gl/sequences");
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
              <FormField label={LABELS.code} name="code" type="code" required error={err} readOnly={!create} value={s?.code}>
                <Input aria-label={LABELS.code} value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} />
              </FormField>
              <FormField label={LABELS.name} name="name" required error={err} readOnly={readOnly} value={s?.name}>
                <Input aria-label={LABELS.name} value={draft.name} onChange={(_, d) => setDraft({ ...draft, name: d.value })} />
              </FormField>
              <FormField label={LABELS.is_active} name="is_active" type="boolean" error={err} readOnly={readOnly} value={s?.is_active}>
                <BoolBox label={LABELS.is_active} checked={draft.is_active} onChange={(v) => setDraft({ ...draft, is_active: v })} />
              </FormField>
            </FieldGrid>
          ),
        },
        {
          key: "format",
          title: "Format et compteur",
          content: (
            <FieldGrid>
              <FormField label={LABELS.prefix} name="prefix" type="code" error={err} readOnly={readOnly} value={s?.prefix}>
                <Input aria-label={LABELS.prefix} value={draft.prefix} onChange={(_, d) => setDraft({ ...draft, prefix: d.value })} />
              </FormField>
              <FormField label={LABELS.padding} name="padding" type="integer" error={err} readOnly={readOnly} value={s?.padding}>
                <Input aria-label={LABELS.padding} type="number" value={draft.padding} onChange={(_, d) => setDraft({ ...draft, padding: d.value })} />
              </FormField>
              <FormField label={LABELS.next_number} name="next_number" type="integer" error={err} readOnly={readOnly} value={s?.next_number}>
                <Input aria-label={LABELS.next_number} type="number" value={draft.next_number} onChange={(_, d) => setDraft({ ...draft, next_number: d.value })} />
              </FormField>
              <FormField label={LABELS.is_continuous} name="is_continuous" type="boolean" error={err} readOnly={readOnly} value={s?.is_continuous}>
                <BoolBox label={LABELS.is_continuous} checked={draft.is_continuous} onChange={(v) => setDraft({ ...draft, is_continuous: v })} />
              </FormField>
              {create ? null : <FormField label={LABELS.last_allocated} name="last_allocated" type="integer" readOnly value={s?.last_allocated} />}
              {create ? null : <FormField label={LABELS.preview} name="preview" type="code" readOnly value={s?.preview} />}
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
