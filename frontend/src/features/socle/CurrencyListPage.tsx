import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { foundationApi, type Currency } from "../../api/foundation";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";

const columns: ColumnDef<Currency>[] = [
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 110 },
  { id: "name", header: "Libellé", accessor: (r) => r.name, width: 320 },
  { id: "decimals", header: "Décimales", type: "integer", accessor: (r) => r.decimals, width: 110 },
];

export function CurrencyListPage() {
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["currencies"], queryFn: foundationApi.listCurrencies });
  return (
    <ListPage
      title="Devises"
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/socle/devises/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/socle/devises/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les devises…"
    />
  );
}
