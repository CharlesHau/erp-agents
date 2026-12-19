import { Input } from "@fluentui/react-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ledgerApi, type JournalName } from "../../api/ledger";
import type { ColumnDef } from "../../components/DataTable";
import { DetailPage, FieldGrid, type DetailMode } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";
import { useEntity } from "../../shell/EntityContext";
import { BoolBox, CodeSelect, codeLabel } from "./controls";

const columns: ColumnDef<JournalName>[] = [
  { id: "code", header: "Nom du journal", type: "code", accessor: (r) => r.code, width: 140 },
  { id: "description", header: "Description", accessor: (r) => r.description, width: 300 },
  { id: "type", header: "Type", accessor: (r) => r.journal_type, width: 110 },
  { id: "sequence", header: "Séquence des pièces", type: "code", accessor: (r) => r.voucher_sequence, width: 180 },
  { id: "active", header: "Actif", type: "boolean", accessor: (r) => r.is_active, width: 80 },
];

export function JournalNameListPage() {
  const navigate = useNavigate();
  const { entity } = useEntity();
  const query = useQuery({ queryKey: ["journal-names", entity], queryFn: () => ledgerApi.listJournalNames(entity) });
  return (
    <ListPage
      title="Noms de journaux"
      subtitle={`Entité ${entity}`}
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/gl/noms-journaux/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/gl/noms-journaux/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les noms de journaux…"
    />
  );
}

const LABELS = {
  code: "Nom du journal",
  description: "Description",
  journal_type: "Type de journal",
  voucher_sequence: "Séquence des pièces",
  is_active: "Actif",
};

/** Détail d'un nom de journal de l'entité courante (type non modifiable). */
export function JournalNameDetailPage({ create = false }: { create?: boolean }) {
  const { code = "" } = useParams();
  const { entity } = useEntity();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ code: "", description: "", journal_type: "GENERAL", voucher_sequence: "", is_active: true });
  const query = useQuery({ queryKey: ["journal-name", entity, code], queryFn: () => ledgerApi.getJournalName(entity, code), enabled: !create });
  const sequences = useQuery({ queryKey: ["number-sequences", entity], queryFn: () => ledgerApi.listSequences(entity) });
  const j = query.data;

  const save = useMutation({
    mutationFn: () =>
      create
        ? ledgerApi.createJournalName(entity, {
            code: draft.code,
            description: draft.description,
            journal_type: draft.journal_type,
            voucher_sequence: draft.voucher_sequence,
          })
        : ledgerApi.patchJournalName(entity, code, {
            description: draft.description,
            voucher_sequence: draft.voucher_sequence,
            is_active: draft.is_active,
          }),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["journal-names", entity] });
      client.setQueryData(["journal-name", entity, saved.code], saved);
      notify.success(create ? `Journal ${saved.code} créé.` : `Journal ${saved.code} enregistré.`);
      setEditing(false);
      if (create) navigate(`/gl/noms-journaux/${encodeURIComponent(saved.code)}`);
    },
  });

  const mode: DetailMode = create ? "create" : editing ? "edit" : "view";
  const readOnly = mode === "view";
  const err = save.error;
  return (
    <DetailPage
      title={create ? "Nouveau nom de journal" : j ? `${j.code} — ${j.description}` : code}
      subtitle={`Entité ${entity}`}
      crumb={create ? "Nouveau journal" : code}
      mode={mode}
      loading={!create && query.isLoading}
      error={err ?? query.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      canEdit={!!j}
      onEdit={() => {
        if (!j) return;
        save.reset();
        setDraft({ ...j });
        setEditing(true);
      }}
      onSave={() => save.mutate()}
      onCancel={() => {
        save.reset();
        if (create) navigate("/gl/noms-journaux");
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
              <FormField label={LABELS.code} name="code" type="code" required error={err} readOnly={!create} value={j?.code}>
                <Input aria-label={LABELS.code} value={draft.code} onChange={(_, d) => setDraft({ ...draft, code: d.value })} />
              </FormField>
              <FormField label={LABELS.description} name="description" required error={err} readOnly={readOnly} value={j?.description}>
                <Input aria-label={LABELS.description} value={draft.description} onChange={(_, d) => setDraft({ ...draft, description: d.value })} />
              </FormField>
              <FormField label={LABELS.journal_type} name="journal_type" type="code" error={err} readOnly={!create} value={j?.journal_type} hint="Non modifiable après création.">
                <Input aria-label={LABELS.journal_type} value={draft.journal_type} onChange={(_, d) => setDraft({ ...draft, journal_type: d.value })} />
              </FormField>
              <FormField label={LABELS.voucher_sequence} name="voucher_sequence" type="code" required error={err} readOnly={readOnly} value={j?.voucher_sequence}>
                <CodeSelect
                  ariaLabel={LABELS.voucher_sequence}
                  value={draft.voucher_sequence}
                  onChange={(v) => setDraft({ ...draft, voucher_sequence: v })}
                  placeholder="—"
                  options={(sequences.data ?? []).map((s) => ({ value: s.code, label: codeLabel(s.code, s.name) }))}
                />
              </FormField>
              {create ? null : (
                <FormField label={LABELS.is_active} name="is_active" type="boolean" error={err} readOnly={readOnly} value={j?.is_active}>
                  <BoolBox label={LABELS.is_active} checked={draft.is_active} onChange={(v) => setDraft({ ...draft, is_active: v })} />
                </FormField>
              )}
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
