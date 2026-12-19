import { Badge, Button, Dialog, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Field, Input, Select } from "@fluentui/react-components";
import { DeleteRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";
import { saisieApi, type Journal } from "../../api/saisie";
import { useEntity } from "../../shell/EntityContext";
import { ConfirmDialog, JournalNameSelect } from "./common";

export const STATUS_LABEL: Record<string, string> = { DRAFT: "Brouillon", POSTED: "Validé" };

export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge appearance="tint" color={status === "POSTED" ? "success" : "warning"}>
      {STATUS_LABEL[status] ?? status}
    </Badge>
  );
}

function NewJournalDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { entity } = useEntity();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const create = useMutation({
    mutationFn: () => saisieApi.createJournal(entity, { journal_name: name, description: description || null }),
    onSuccess: async (j) => {
      await client.invalidateQueries({ queryKey: ["journals"] });
      onClose();
      navigate(`/gl/journaux/${encodeURIComponent(j.journal_number)}`);
    },
  });
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && d.type === "escapeKeyDown" && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Nouveau journal général</DialogTitle>
          <DialogContent style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <ApiErrorBar error={create.error} fieldLabels={{ journal_name: "Nom de journal", description: "Description" }} />
            <Field label="Nom de journal" required>
              <JournalNameSelect value={name} onChange={setName} ariaLabel="Nom de journal du nouveau journal" placeholder="— choisir —" />
            </Field>
            <Field label="Description">
              <Input value={description} onChange={(_, d) => setDescription(d.value)} />
            </Field>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Annuler
            </Button>
            <Button appearance="primary" disabled={create.isPending} onClick={() => create.mutate()}>
              Créer
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

export function JournalListPage() {
  const { entity } = useEntity();
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [status, setStatus] = useState("");
  const [journalName, setJournalName] = useState("");
  const [creating, setCreating] = useState(false);
  const [toDelete, setToDelete] = useState<Journal | null>(null);

  const query = useQuery({
    queryKey: ["journals", entity, status, journalName],
    queryFn: () => saisieApi.listJournals(entity, status || undefined, journalName || undefined),
  });
  const del = useMutation({
    mutationFn: (j: Journal) => saisieApi.deleteJournal(entity, j.journal_number),
    onSuccess: async (_, j) => {
      setToDelete(null);
      await client.invalidateQueries({ queryKey: ["journals"] });
      notify.success(`Journal ${j.journal_number} supprimé.`);
    },
    onError: () => setToDelete(null),
  });

  const columns = useMemo<ColumnDef<Journal>[]>(
    () => [
      { id: "journal_number", header: "Numéro de journal", type: "code", accessor: (r) => r.journal_number, width: 150 },
      { id: "journal_name", header: "Nom de journal", type: "code", accessor: (r) => r.journal_name, width: 130 },
      { id: "description", header: "Description", accessor: (r) => r.description, width: 280 },
      { id: "status", header: "Statut", accessor: (r) => STATUS_LABEL[r.status] ?? r.status, width: 110, renderCell: (r) => <StatusBadge status={r.status} /> },
      { id: "line_count", header: "Lignes", type: "integer", accessor: (r) => r.line_count, width: 80 },
      { id: "posted_at", header: "Validé le", accessor: (r) => (r.posted_at ? new Date(r.posted_at).toLocaleString("fr-FR") : ""), width: 160 },
      {
        id: "delete", header: "", accessor: () => "", width: 60, sortable: false,
        renderCell: (r) =>
          r.status === "DRAFT" ? (
            <Button
              size="small" appearance="subtle" icon={<DeleteRegular />}
              aria-label={`Supprimer le journal ${r.journal_number}`}
              onClick={(e) => { e.stopPropagation(); setToDelete(r); }}
              onKeyDown={(e) => e.stopPropagation()}
            />
          ) : null,
      },
    ],
    [],
  );

  return (
    <>
      <ListPage
        title="Journaux généraux"
        columns={columns}
        rows={query.data}
        loading={query.isLoading}
        error={query.error ?? del.error}
        getRowId={(r) => r.journal_number}
        onRowClick={(r) => navigate(`/gl/journaux/${encodeURIComponent(r.journal_number)}`)}
        onNew={() => setCreating(true)}
        onRefresh={() => void query.refetch()}
        filters={
          <>
            <Field label="Statut">
              <Select aria-label="Statut" value={status} onChange={(_, d) => setStatus(d.value)}>
                <option value="">Tous</option>
                <option value="DRAFT">Brouillon</option>
                <option value="POSTED">Validé</option>
              </Select>
            </Field>
            <Field label="Nom de journal">
              <JournalNameSelect value={journalName} onChange={setJournalName} ariaLabel="Filtre nom de journal" />
            </Field>
          </>
        }
        emptyText="Aucun journal pour ces critères."
      />
      {creating ? <NewJournalDialog open onClose={() => setCreating(false)} /> : null}
      <ConfirmDialog
        open={toDelete !== null}
        title="Supprimer le journal"
        confirmLabel="Supprimer"
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && del.mutate(toDelete)}
      >
        Supprimer le brouillon {toDelete?.journal_number} et ses lignes ?
      </ConfirmDialog>
    </>
  );
}
