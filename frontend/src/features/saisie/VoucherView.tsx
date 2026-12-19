import { Badge, MessageBar, MessageBarBody, MessageBarTitle, Text, makeStyles, tokens } from "@fluentui/react-components";
import { useMemo } from "react";
import type { Posting, Voucher } from "../../api/saisie";
import { DataTable, type ColumnDef } from "../../components/DataTable";
import { VoucherLink, useBodyStyles, useCurrencyDecimals } from "./common";

type PostedLine = Voucher["lines"][number];

/** Lignes d'une pièce : montant transaction, taux, montant comptable. */
export function VoucherLinesTable({ voucher }: { voucher: Voucher }) {
  const cur = useCurrencyDecimals();
  const columns = useMemo<ColumnDef<PostedLine>[]>(
    () => [
      { id: "n", header: "Ligne", type: "integer", accessor: (l) => l.line_number, width: 70 },
      { id: "account", header: "Compte", type: "code", accessor: (l) => l.account, width: 100 },
      { id: "display", header: "Combinaison", type: "code", accessor: (l) => l.display_value, width: 260 },
      { id: "currency", header: "Devise", type: "code", accessor: (l) => l.currency, width: 80 },
      {
        id: "tx", header: "Montant transaction", type: "amount", accessor: (l) => l.transaction_amount, width: 160,
        renderCell: (l) => cur.format(l.transaction_amount, l.currency),
      },
      { id: "rate", header: "Taux", type: "rate", accessor: (l) => l.exchange_rate, width: 120 },
      {
        id: "acc", header: "Montant comptable", type: "amount", accessor: (l) => l.accounting_amount, width: 160,
        renderCell: (l) => cur.format(l.accounting_amount, cur.accountingCurrency),
      },
      {
        id: "reversal", header: "Date d'extourne", type: "date", accessor: (l) => l.reversal_date ?? "", width: 130,
      },
      { id: "text", header: "Texte", accessor: (l) => l.text, width: 240 },
    ],
    [cur],
  );
  return (
    <DataTable columns={columns} rows={voucher.lines} getRowId={(l) => String(l.line_number)} ariaLabel={`Lignes de la pièce ${voucher.voucher}`} emptyText="Aucune ligne." />
  );
}

const useStyles = makeStyles({
  voucher: { display: "flex", flexDirection: "column", gap: "4px", marginTop: "8px" },
  head: { display: "flex", gap: "12px", alignItems: "center" },
});

/** Résultat d'une validation ou d'une simulation : pièces (numéro, date, période) et lignes. */
export function PostingResult({ posting }: { posting: Posting }) {
  const styles = useStyles();
  const body = useBodyStyles();
  const total = posting.vouchers.length;
  return (
    <MessageBar intent={posting.dry_run ? "info" : "success"} layout="multiline" data-testid="posting-result">
      <MessageBarBody>
        <MessageBarTitle>
          {posting.dry_run
            ? `Simulation réussie : ${total} pièce${total > 1 ? "s" : ""} serai${total > 1 ? "ent" : "t"} créée${total > 1 ? "s" : ""} (rien n'a été validé).`
            : `Journal ${posting.journal_number} validé : ${total} pièce${total > 1 ? "s" : ""} créée${total > 1 ? "s" : ""}.`}
        </MessageBarTitle>
        {posting.dry_run ? <div role="note">Numéros non définitifs (simulation) : ils seront attribués à la validation.</div> : null}
        {posting.vouchers.map((v) => (
          <div key={v.voucher} className={styles.voucher}>
            <div className={styles.head}>
              {posting.dry_run ? <Text weight="semibold">{v.voucher}</Text> : <VoucherLink voucher={v.voucher} />}
              {v.provisional ? <Badge appearance="outline">numéro prévisionnel</Badge> : null}
              <span className={body.muted}>
                {v.accounting_date.split("-").reverse().join("/")} — période {v.period.fiscal_year}/{v.period.number} — {v.journal_name}
              </span>
            </div>
            <div className={body.box} style={{ background: tokens.colorNeutralBackground1 }}>
              <VoucherLinesTable voucher={v} />
            </div>
          </div>
        ))}
      </MessageBarBody>
    </MessageBar>
  );
}
