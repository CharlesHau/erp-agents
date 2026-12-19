import { Badge, Button, Dialog, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Field, Input, Text, makeStyles, tokens } from "@fluentui/react-components";
import { ArrowClockwiseRegular, ArrowUndoRegular, SearchRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { saisieApi } from "../../api/saisie";
import { ActionBar, type ActionDef } from "../../components/ActionBar";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import { PageHeader } from "../../components/PageHeader";
import { useNotify } from "../../components/notifications";
import { formatDate, parseFrenchDate } from "../../lib/format";
import { useEntity } from "../../shell/EntityContext";
import { JournalNameSelect, VoucherLink, dateToApi, useBodyStyles, useLeaveOnEntityChange } from "./common";
import { VoucherLinesTable } from "./VoucherView";

const useStyles = makeStyles({
  info: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: "8px 24px", padding: "12px 16px", backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
  label: { display: "block", color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
});

/** Recherche d'une pièce validée par son numéro. */
export function VoucherSearchPage() {
  const body = useBodyStyles();
  const navigate = useNavigate();
  const [number, setNumber] = useState("");
  const open = () => number.trim() && navigate(`/gl/pieces/${encodeURIComponent(number.trim().toUpperCase())}`);
  return (
    <>
      <PageHeader title="Pièces validées" />
      <div className={body.body}>
        <form
          className={body.filters}
          onSubmit={(e) => {
            e.preventDefault();
            open();
          }}
        >
          <Field label="Numéro de pièce">
            <Input contentBefore={<SearchRegular />} aria-label="Numéro de pièce" placeholder="ex. OD00001" value={number} onChange={(_, d) => setNumber(d.value)} />
          </Field>
          <Button type="submit" appearance="primary">
            Ouvrir la pièce
          </Button>
        </form>
        <Text className={body.muted}>
          Saisissez le numéro de pièce attribué à la validation, ou parcourez la liste des <Link to="/gl/ecritures">écritures</Link>.
        </Text>
      </div>
    </>
  );
}

function ReverseDialog({ voucher, onClose }: { voucher: string; onClose: () => void }) {
  const { entity } = useEntity();
  const client = useQueryClient();
  const navigate = useNavigate();
  const notify = useNotify();
  const [date, setDate] = useState("");
  const dateInvalid = date.trim() !== "" && parseFrenchDate(date) === "";
  const [journal, setJournal] = useState("");
  const [text, setText] = useState("");
  const reverse = useMutation({
    mutationFn: () =>
      saisieApi.reverse(entity, voucher, {
        accounting_date: dateToApi(date),
        journal_name: journal || null,
        text: text.trim() || null,
      }),
    onSuccess: async (v) => {
      await client.invalidateQueries({ queryKey: ["voucher"] });
      await client.invalidateQueries({ queryKey: ["entries"] });
      await client.invalidateQueries({ queryKey: ["scheduled"] });
      notify.success(`Pièce ${v.voucher} créée : contre-passation de ${voucher}.`);
      onClose();
      navigate(`/gl/pieces/${encodeURIComponent(v.voucher)}`);
    },
  });
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && d.type === "escapeKeyDown" && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Contre-passer la pièce {voucher}</DialogTitle>
          <DialogContent style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <ApiErrorBar error={reverse.error} fieldLabels={{ accounting_date: "Date", journal_name: "Nom de journal", text: "Texte" }} />
            <Field
              label="Date de contre-passation"
              hint="Vide : date par défaut de l'API."
              validationState={dateInvalid ? "error" : "none"}
              validationMessage={dateInvalid ? "Date non reconnue : saisissez JJ/MM/AAAA ou laissez vide." : undefined}
            >
              <Input aria-label="Date de contre-passation" placeholder="JJ/MM/AAAA" value={date} onChange={(_, d) => setDate(d.value)} />
            </Field>
            <Field label="Nom de journal (facultatif)">
              <JournalNameSelect value={journal} onChange={setJournal} ariaLabel="Nom de journal de la contre-passation" placeholder="Identique à la pièce" />
            </Field>
            <Field label="Texte">
              <Input aria-label="Texte de la contre-passation" value={text} onChange={(_, d) => setText(d.value)} />
            </Field>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Annuler
            </Button>
            <Button appearance="primary" disabled={reverse.isPending || dateInvalid} onClick={() => reverse.mutate()}>
              Contre-passer
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/** Détail d'une pièce validée : en-tête, lignes (transaction, taux, comptable), liens de contre-passation. */
export function VoucherPage() {
  const { voucher = "" } = useParams();
  useLeaveOnEntityChange("/gl/pieces");
  const { entity } = useEntity();
  const styles = useStyles();
  const body = useBodyStyles();
  const [reversing, setReversing] = useState(false);
  const q = useQuery({ queryKey: ["voucher", entity, voucher], queryFn: () => saisieApi.getVoucher(entity, voucher) });
  const v = q.data;
  const actions: ActionDef[] = [
    { key: "reverse", label: "Contre-passer", icon: <ArrowUndoRegular />, primary: true, onClick: () => setReversing(true), disabled: !v },
    { key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: () => void q.refetch(), separatorBefore: true },
  ];
  return (
    <>
      <PageHeader title={`Pièce ${voucher}`} crumb={voucher} />
      <ActionBar actions={actions} />
      <div className={body.body}>
        <ApiErrorBar error={q.error} />
        {v ? (
          <>
            <div className={styles.info} aria-label="En-tête de la pièce">
              <div><span className={styles.label}>Numéro de pièce</span><Text>{v.voucher}</Text></div>
              <div><span className={styles.label}>Date comptable</span><Text>{formatDate(v.accounting_date)}</Text></div>
              {v.reversal_date ? <div><span className={styles.label}>Date d'extourne</span><Text>{formatDate(v.reversal_date)}</Text></div> : null}
              <div><span className={styles.label}>Période</span><Text>{v.period.fiscal_year} / {v.period.number}</Text></div>
              <div><span className={styles.label}>Nom de journal</span><Text>{v.journal_name}</Text></div>
              <div><span className={styles.label}>Journal</span><Link to={`/gl/journaux/${encodeURIComponent(v.journal_number)}`}>{v.journal_number}</Link></div>
              <div><span className={styles.label}>Type de transaction</span><Badge appearance="outline">{v.transaction_type}</Badge></div>
              <div><span className={styles.label}>Validée le</span><Text>{v.posted_at ? new Date(v.posted_at).toLocaleString("fr-FR") : "—"}</Text></div>
              <div><span className={styles.label}>Contre-passe</span><VoucherLink voucher={v.reverses} /></div>
              <div><span className={styles.label}>Contre-passée par</span><VoucherLink voucher={v.reversed_by} /></div>
            </div>
            <div className={body.box}>
              <VoucherLinesTable voucher={v} />
            </div>
          </>
        ) : null}
      </div>
      {reversing ? <ReverseDialog voucher={voucher} onClose={() => setReversing(false)} /> : null}
    </>
  );
}
