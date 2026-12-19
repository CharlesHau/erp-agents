import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { foundationApi, type FiscalCalendar } from "../../api/foundation";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";

const columns: ColumnDef<FiscalCalendar>[] = [
  { id: "code", header: "Code", type: "code", accessor: (r) => r.code, width: 140 },
  { id: "name", header: "Nom", accessor: (r) => r.name, width: 360 },
];

export function CalendarListPage() {
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["fiscal-calendars"], queryFn: foundationApi.listFiscalCalendars });
  return (
    <ListPage
      title="Calendriers fiscaux"
      columns={columns}
      rows={query.data}
      loading={query.isLoading}
      error={query.error}
      getRowId={(r) => r.code}
      onRowClick={(r) => navigate(`/socle/calendriers/${encodeURIComponent(r.code)}`)}
      onNew={() => navigate("/socle/calendriers/nouveau")}
      onRefresh={() => void query.refetch()}
      filterPlaceholder="Filtrer les calendriers…"
    />
  );
}
