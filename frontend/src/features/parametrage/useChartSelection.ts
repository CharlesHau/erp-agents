import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { ledgerApi } from "../../api/ledger";
import { useEntity } from "../../shell/EntityContext";

/**
 * Plan de comptes affiché par un écran : paramètre d'URL `chart`, sinon plan du ledger de l'entité
 * courante (s'il existe), sinon premier plan de la liste.
 */
export function useChartSelection() {
  const { entity } = useEntity();
  const [params, setParams] = useSearchParams();
  const charts = useQuery({ queryKey: ["charts"], queryFn: ledgerApi.listCharts });
  const ledger = useQuery({ queryKey: ["ledger", entity], queryFn: () => ledgerApi.getLedger(entity), retry: false });
  const fromUrl = params.get("chart") ?? "";
  const chart = fromUrl || ledger.data?.chart_of_accounts || charts.data?.[0]?.code || "";
  const setChart = (code: string) => {
    const next = new URLSearchParams(params);
    if (code) next.set("chart", code);
    else next.delete("chart");
    setParams(next, { replace: true });
  };
  return { chart, setChart, charts: charts.data ?? [], loading: charts.isLoading, error: charts.error };
}
