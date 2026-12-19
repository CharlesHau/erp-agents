import { Field, MessageBar, MessageBarBody, MessageBarTitle, Text } from "@fluentui/react-components";
import { ArrowUndoRegular, PlayRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { saisieApi, type ScheduledReversal, type ScheduledRun } from "../../api/saisie";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { useNotify } from "../../components/notifications";
import { formatDate } from "../../lib/format";
import { useEntity } from "../../shell/EntityContext";
import { ConfirmDialog, FrenchDateInput, VoucherLink, todayIso, useBodyStyles } from "./common";

function RunResult({ run }: { run: ScheduledRun }) {
  const body = useBodyStyles();
  return (
    <MessageBar intent={run.refused.length > 0 ? "warning" : "success"} layout="multiline" data-testid="run-result">
      <MessageBarBody>
        <MessageBarTitle>
          {run.dry_run ? "Simulation" : "Exécution"} jusqu'au {formatDate(run.up_to)} : {run.created.length} pièce{run.created.length > 1 ? "s" : ""} {run.dry_run ? "à créer" : "créée"}
          {run.created.length > 1 ? "s" : ""}, {run.refused.length} refusée{run.refused.length > 1 ? "s" : ""}, {run.pending.length} restante{run.pending.length > 1 ? "s" : ""}.
        </MessageBarTitle>
        {run.created.length > 0 ? (
          <div>
            Pièces de contre-passation : {run.created.map((v, i) => (
              <span key={v.voucher}>{i > 0 ? ", " : ""}{run.dry_run ? v.voucher : <VoucherLink voucher={v.voucher} />}{v.reverses ? ` (contre-passe ${v.reverses})` : ""}</span>
            ))}
          </div>
        ) : null}
        {run.refused.map((r) => (
          <div key={r.voucher}>
            <Text weight="semibold">Pièce {r.voucher} refusée</Text> (extourne du {formatDate(r.reversal_date)}) :
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {r.violations.map((v, i) => (
                <li key={i}>
                  <strong>{v.code}</strong> — {v.message}
                  {v.field ? <span className={body.muted}> (champ : {v.field})</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </MessageBarBody>
    </MessageBar>
  );
}

/** Extournes planifiées à une date, et exécution des extournes dues. */
export function ScheduledReversalsPage() {
  const { entity } = useEntity();
  const client = useQueryClient();
  const notify = useNotify();
  const [upTo, setUpTo] = useState(todayIso());
  const [run, setRun] = useState<ScheduledRun | null>(null);
  const [confirmRun, setConfirmRun] = useState(false);
  const q = useQuery({ queryKey: ["scheduled", entity, upTo], queryFn: () => saisieApi.listScheduled(entity, upTo), enabled: !!upTo });
  const exec = useMutation({
    mutationFn: (dryRun: boolean) => saisieApi.runScheduled(entity, upTo, dryRun),
    onMutate: () => setRun(null),
    onSuccess: async (r) => {
      setRun(r);
      if (!r.dry_run) {
        await Promise.all([client.invalidateQueries({ queryKey: ["scheduled"] }), client.invalidateQueries({ queryKey: ["entries"] }), client.invalidateQueries({ queryKey: ["voucher"] })]);
        notify.success(`${r.created.length} extourne(s) exécutée(s).`);
      }
    },
  });

  const columns = useMemo<ColumnDef<ScheduledReversal>[]>(
    () => [
      { id: "voucher", header: "Pièce", type: "code", accessor: (r) => r.voucher, width: 130, renderCell: (r) => <VoucherLink voucher={r.voucher} /> },
      { id: "date", header: "Date comptable", type: "date", accessor: (r) => r.accounting_date, width: 130 },
      { id: "reversal", header: "Date d'extourne", type: "date", accessor: (r) => r.reversal_date, width: 130 },
      { id: "journal", header: "Nom de journal", type: "code", accessor: (r) => r.journal_name, width: 130 },
    ],
    [],
  );

  return (
    <ListPage
      title="Extournes planifiées"
      columns={columns}
      rows={upTo ? q.data : []}
      loading={q.isLoading}
      error={q.error ?? exec.error}
      getRowId={(r) => r.voucher}
      onRefresh={() => void q.refetch()}
      actions={[
        { key: "dry", label: "Simuler l'exécution", icon: <PlayRegular />, onClick: () => exec.mutate(true), disabled: !upTo || exec.isPending },
        { key: "run", label: `Exécuter les extournes jusqu'au ${upTo ? formatDate(upTo) : "…"}`, icon: <ArrowUndoRegular />, onClick: () => setConfirmRun(true), disabled: !upTo || exec.isPending, primary: true },
      ]}
      filters={
        <Field label="Extournes dues jusqu'au" validationMessage={upTo ? undefined : "Date au format JJ/MM/AAAA"} validationState={upTo ? "none" : "error"}>
          <FrenchDateInput value={upTo} ariaLabel="Date limite" onChange={setUpTo} />
        </Field>
      }
      footer={
        <>
          {run ? <RunResult run={run} /> : undefined}
          <ConfirmDialog
            open={confirmRun}
            title="Exécuter les extournes"
            confirmLabel="Exécuter"
            onCancel={() => setConfirmRun(false)}
            onConfirm={() => {
              setConfirmRun(false);
              exec.mutate(false);
            }}
          >
            Exécuter les extournes jusqu'au {upTo ? formatDate(upTo) : "…"} ? {(q.data ?? []).length} extourne{(q.data ?? []).length > 1 ? "s" : ""} affichée{(q.data ?? []).length > 1 ? "s" : ""} serai
            {(q.data ?? []).length > 1 ? "ent" : "t"} concernée{(q.data ?? []).length > 1 ? "s" : ""}. Les pièces créées seront définitives.
          </ConfirmDialog>
        </>
      }
      emptyText="Aucune extourne planifiée à cette date."
    />
  );
}
