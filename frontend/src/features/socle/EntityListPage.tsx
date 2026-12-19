import { Field, Select } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { foundationApi, type LegalEntity } from "../../api/foundation";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";

const columns: ColumnDef<LegalEntity>[] = [
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 100 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 300 },
  { id: "country", header: "Pays", type: "code", accessor: (r) => r.country_code, width: 80 },
  { id: "currency", header: "Devise comptable", type: "code", accessor: (r) => r.accounting_currency, width: 150 },
  { id: "active", header: "Active", type: "boolean", accessor: (r) => r.is_active, width: 90 },
];

export function EntityListPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<"" | "true" | "false">("");
  const query = useQuery({
    queryKey: ["legal-entities", "list", status],
    queryFn: () => foundationApi.listLegalEntities(status === "" ? undefined : status === "true"),
  });
  return (
    <ListPage
      title="Entités juridiques"
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/socle/entites/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/socle/entites/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les entités…"
      filters={
        <Field label="Statut">
          <Select aria-label="Statut des entités" value={status} onChange={(_, d) => setStatus(d.value as "" | "true" | "false")}>
            <option value="">Toutes</option>
            <option value="true">Actives</option>
            <option value="false">Inactives</option>
          </Select>
        </Field>
      }
    />
  );
}
