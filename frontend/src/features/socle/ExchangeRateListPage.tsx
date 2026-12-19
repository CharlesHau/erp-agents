import { Button, Field, Input, Select, Text, makeStyles, tokens } from "@fluentui/react-components";
import { SearchRegular } from "@fluentui/react-icons";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { foundationApi, type ExchangeRate } from "../../api/foundation";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import type { ColumnDef } from "../../components/DataTable";
import { ListPage } from "../../components/ListPage";
import { formatDate, formatDecimal } from "../../lib/format";
import { CurrencySelect } from "./CurrencySelect";

const columns: ColumnDef<ExchangeRate>[] = [
  { id: "from", header: "Devise de", type: "code", accessor: (r) => r.from_currency, width: 110 },
  { id: "to", header: "Devise vers", type: "code", accessor: (r) => r.to_currency, width: 110 },
  { id: "type", header: "Type", accessor: (r) => r.rate_type, width: 130 },
  { id: "valid_from", header: "Valide à partir du", type: "date", accessor: (r) => r.valid_from, width: 160 },
  { id: "rate", header: "Taux", type: "rate", accessor: (r) => r.rate, width: 180 },
];

const useStyles = makeStyles({
  tool: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: "12px",
    padding: "12px",
    backgroundColor: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  result: { fontSize: tokens.fontSizeBase400, fontWeight: tokens.fontWeightSemibold },
});

/** Outil « taux applicable à une date » (GET /exchange-rates/lookup). */
function RateLookupTool({ from, to }: { from: string; to: string }) {
  const styles = useStyles();
  const [f, setF] = useState(from);
  const [t, setT] = useState(to);
  const [onDate, setOnDate] = useState("");
  const [type, setType] = useState("DEFAULT");
  const lookup = useMutation({ mutationFn: () => foundationApi.lookupExchangeRate(f, t, onDate, type) });
  return (
    <section aria-label="Taux applicable à une date">
      <Text weight="semibold" block style={{ marginBottom: 4 }}>
        Taux applicable à une date
      </Text>
      <div className={styles.tool}>
        <Field label="Devise de">
          <CurrencySelect value={f || from} onChange={setF} ariaLabel="Recherche : devise de" />
        </Field>
        <Field label="Devise vers">
          <CurrencySelect value={t || to} onChange={setT} ariaLabel="Recherche : devise vers" />
        </Field>
        <Field label="À la date du">
          <Input type="date" aria-label="Recherche : date" value={onDate} onChange={(_, d) => setOnDate(d.value)} />
        </Field>
        <Field label="Type">
          <Input aria-label="Recherche : type de taux" value={type} onChange={(_, d) => setType(d.value)} />
        </Field>
        <Button
          appearance="primary"
          icon={<SearchRegular />}
          onClick={() => {
            if (!f) setF(from);
            if (!t) setT(to);
            lookup.mutate();
          }}
        >
          Rechercher le taux
        </Button>
      </div>
      <div style={{ marginTop: 8 }}>
        <ApiErrorBar error={lookup.error} />
        {lookup.data ? (
          <Text className={styles.result} data-testid="lookup-result">
            1 {lookup.data.from_currency} = {formatDecimal(lookup.data.rate, 10)} {lookup.data.to_currency} au {formatDate(lookup.data.on_date)} ({lookup.data.rate_type})
          </Text>
        ) : null}
      </div>
    </section>
  );
}

export function ExchangeRateListPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const type = params.get("type") ?? "";
  const ready = from !== "" && to !== "";
  const query = useQuery({
    queryKey: ["exchange-rates", from, to],
    queryFn: () => foundationApi.listExchangeRates(from, to),
    enabled: ready,
  });

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  const types = useMemo(() => [...new Set((query.data ?? []).map((r) => r.rate_type))].sort(), [query.data]);
  const rows = useMemo(() => (type ? (query.data ?? []).filter((r) => r.rate_type === type) : query.data), [query.data, type]);

  return (
    <ListPage
      title="Taux de change"
      columns={columns}
      rows={ready ? rows : undefined}
      loading={ready && query.isLoading}
      error={query.error}
      getRowId={(r) => `${r.from_currency}|${r.to_currency}|${r.rate_type}|${r.valid_from}`}
      onNew={() => navigate(`/socle/taux-de-change/nouveau?from=${from}&to=${to}`)}
      onRefresh={ready ? () => void query.refetch() : undefined}
      emptyText="Aucun taux pour cette paire de devises."
      notice={
        ready ? undefined : <Text>Choisissez une devise d'origine et une devise de destination pour afficher les taux.</Text>
      }
      filters={
        <>
          <Field label="Devise de">
            <CurrencySelect value={from} onChange={(v) => setParam("from", v)} ariaLabel="Devise de" />
          </Field>
          <Field label="Devise vers">
            <CurrencySelect value={to} onChange={(v) => setParam("to", v)} ariaLabel="Devise vers" />
          </Field>
          <Field label="Type">
            <Select aria-label="Type de taux" value={type} onChange={(_, d) => setParam("type", d.value)}>
              <option value="">Tous</option>
              {types.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </Select>
          </Field>
        </>
      }
      footer={<RateLookupTool from={from} to={to} />}
    />
  );
}
