import { Field, Input } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { saisieApi, type Voucher } from "../../api/saisie";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { useEntity } from "../../shell/EntityContext";
import { FrenchDateInput, JournalNameSelect, VoucherLink } from "./common";

/** Écritures validées de l'entité courante (une ligne par pièce), filtres de l'API. */
export function EntriesPage() {
  const { entity } = useEntity();
  const navigate = useNavigate();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [journalName, setJournalName] = useState("");
  const [type, setType] = useState("");
  const [account, setAccount] = useState("");
  const filters = { from_date: from || undefined, to_date: to || undefined, journal_name: journalName || undefined, transaction_type: type.trim() || undefined, account: account.trim() || undefined };
  const q = useQuery({ queryKey: ["entries", entity, filters], queryFn: () => saisieApi.listEntries(entity, filters) });

  const columns = useMemo<ColumnDef<Voucher>[]>(
    () => [
      { id: "voucher", header: "Pièce", type: "code", accessor: (r) => r.voucher, width: 130, renderCell: (r) => <VoucherLink voucher={r.voucher} /> },
      { id: "date", header: "Date comptable", type: "date", accessor: (r) => r.accounting_date, width: 120 },
      { id: "period", header: "Période", accessor: (r) => `${r.period.fiscal_year} / ${r.period.number}`, width: 100 },
      { id: "journal_name", header: "Nom de journal", type: "code", accessor: (r) => r.journal_name, width: 120 },
      { id: "journal_number", header: "Journal", type: "code", accessor: (r) => r.journal_number, width: 130 },
      { id: "type", header: "Type", type: "code", accessor: (r) => r.transaction_type, width: 110 },
      { id: "lines", header: "Lignes", type: "integer", accessor: (r) => r.lines.length, width: 80 },
      { id: "reverses", header: "Contre-passe", type: "code", accessor: (r) => r.reverses, width: 120, renderCell: (r) => (r.reverses ? <VoucherLink voucher={r.reverses} /> : null) },
      { id: "reversed_by", header: "Contre-passée par", type: "code", accessor: (r) => r.reversed_by, width: 140, renderCell: (r) => (r.reversed_by ? <VoucherLink voucher={r.reversed_by} /> : null) },
    ],
    [],
  );

  return (
    <ListPage
      title="Écritures"
      columns={columns}
      rows={q.data}
      loading={q.isLoading}
      error={q.error}
      getRowId={(r) => r.voucher}
      onRowClick={(r) => navigate(`/gl/pieces/${encodeURIComponent(r.voucher)}`)}
      onRefresh={() => void q.refetch()}
      filters={
        <>
          <Field label="Du"><FrenchDateInput value="" ariaLabel="Date de début" onChange={setFrom} /></Field>
          <Field label="Au"><FrenchDateInput value="" ariaLabel="Date de fin" onChange={setTo} /></Field>
          <Field label="Nom de journal"><JournalNameSelect value={journalName} onChange={setJournalName} ariaLabel="Filtre nom de journal" /></Field>
          <Field label="Type de transaction"><Input aria-label="Type de transaction" placeholder="GENERAL" value={type} onChange={(_, d) => setType(d.value)} /></Field>
          <Field label="Compte"><Input aria-label="Compte" value={account} onChange={(_, d) => setAccount(d.value)} /></Field>
        </>
      }
      emptyText="Aucune écriture pour ces critères."
    />
  );
}
