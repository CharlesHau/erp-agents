import { Button, Field, Input, Select, Spinner, Text, makeStyles, tokens } from "@fluentui/react-components";
import { ArrowClockwiseRegular, CheckmarkCircleRegular } from "@fluentui/react-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { foundationApi, type PeriodStatus } from "../../api/foundation";
import { ActionBar } from "../../components/ActionBar";
import { ApiErrorBar } from "../../components/ApiErrorBar";
import { PageHeader } from "../../components/PageHeader";
import { useNotify } from "../../components/notifications";
import { formatDate } from "../../lib/format";
import { useEntity } from "../../shell/EntityContext";
import { PERIOD_STATUSES } from "./FiscalYearPages";

const useStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "flex", flexDirection: "column", gap: "12px" },
  wrap: { overflowX: "auto", backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}` },
  table: { borderCollapse: "collapse", width: "100%" },
  th: {
    padding: "4px 8px",
    textAlign: "left",
    fontWeight: tokens.fontWeightSemibold,
    backgroundColor: tokens.colorNeutralBackground3,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
    whiteSpace: "nowrap",
  },
  td: { padding: "2px 4px", borderBottom: `1px solid ${tokens.colorNeutralStroke3}`, minWidth: "120px" },
  rowHead: { padding: "4px 8px", whiteSpace: "nowrap", fontWeight: tokens.fontWeightSemibold, borderBottom: `1px solid ${tokens.colorNeutralStroke3}` },
  tool: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: "12px",
    padding: "12px",
    backgroundColor: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  OPEN: { backgroundColor: tokens.colorPaletteGreenBackground1 },
  ON_HOLD: { backgroundColor: tokens.colorPaletteYellowBackground1 },
  CLOSED: { backgroundColor: tokens.colorPaletteRedBackground1 },
});

const statusClass = (s: string) => (s === "OPEN" || s === "ON_HOLD" || s === "CLOSED" ? s : undefined);

interface YearRow {
  key: string;
  calendar: string;
  year: string;
  periods: Map<number, PeriodStatus>;
}

/** Statuts des périodes de l'entité courante : grille exercice × périodes et contrôle de comptabilisation. */
export function PeriodStatusPage() {
  const styles = useStyles();
  const { entity } = useEntity();
  const client = useQueryClient();
  const notify = useNotify();
  const [onDate, setOnDate] = useState("");
  const key = ["period-statuses", entity];
  const query = useQuery({ queryKey: key, queryFn: () => foundationApi.listPeriodStatuses(entity) });

  const change = useMutation({
    mutationFn: (v: { p: PeriodStatus; status: string }) =>
      foundationApi.setPeriodStatus(entity, v.p.calendar, v.p.year, v.p.period_number, v.status),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: key });
      notify.success(`Période ${saved.period_number} de l'exercice ${saved.year} : statut enregistré.`);
    },
  });
  const check = useMutation({ mutationFn: () => foundationApi.postingCheck(entity, onDate) });
  const resetCheck = check.reset;
  // Le résultat du contrôle ne vaut que pour l'entité pour laquelle il a été demandé.
  useEffect(() => resetCheck(), [entity, resetCheck]);

  const { rows, numbers } = useMemo(() => {
    const byYear = new Map<string, YearRow>();
    const nums = new Set<number>();
    for (const s of query.data ?? []) {
      const k = `${s.calendar}|${s.year}`;
      const row = byYear.get(k) ?? { key: k, calendar: s.calendar, year: s.year, periods: new Map() };
      row.periods.set(s.period_number, s);
      byYear.set(k, row);
      nums.add(s.period_number);
    }
    return { rows: [...byYear.values()], numbers: [...nums].sort((a, b) => a - b) };
  }, [query.data]);

  return (
    <>
      <PageHeader title="Statuts des périodes" subtitle={`Entité ${entity}`} />
      <ActionBar actions={[{ key: "refresh", label: "Actualiser", icon: <ArrowClockwiseRegular />, onClick: () => void query.refetch() }]} />
      <div className={styles.body}>
        <ApiErrorBar error={change.error ?? query.error} onDismiss={() => change.reset()} />
        {query.isLoading ? (
          <Spinner label="Chargement…" />
        ) : (
          <div className={styles.wrap}>
            <table className={styles.table} aria-label="Statuts des périodes">
              <thead>
                <tr>
                  <th className={styles.th}>Exercice</th>
                  {numbers.map((n) => (
                    <th key={n} className={styles.th}>
                      P{n}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.key}>
                    <th scope="row" className={styles.rowHead}>
                      {r.year} <Text size={200}>({r.calendar})</Text>
                    </th>
                    {numbers.map((n) => {
                      const p = r.periods.get(n);
                      return (
                        <td key={n} className={styles.td}>
                          {p ? (
                            <Select
                              size="small"
                              className={statusClass(p.status) ? styles[statusClass(p.status) as "OPEN"] : undefined}
                              aria-label={`Statut ${r.year} période ${n}`}
                              title={`${p.period_name} : ${formatDate(p.start_date)} – ${formatDate(p.end_date)}`}
                              value={p.status}
                              disabled={change.isPending}
                              onChange={(_, d) => change.mutate({ p, status: d.value })}
                            >
                              {PERIOD_STATUSES.map((s) => (
                                <option key={s.value} value={s.value}>
                                  {s.label}
                                </option>
                              ))}
                            </Select>
                          ) : null}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                {rows.length === 0 ? (
                  <tr>
                    <td className={styles.td} colSpan={Math.max(numbers.length, 1) + 1}>
                      Aucun statut de période pour cette entité.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        )}

        <section aria-label="Contrôle de comptabilisation">
          <Text weight="semibold" block style={{ marginBottom: 4 }}>
            Peut-on comptabiliser à cette date ?
          </Text>
          <div className={styles.tool}>
            <Field label="À la date du">
              <Input type="date" aria-label="Contrôle : date" value={onDate} onChange={(_, d) => setOnDate(d.value)} />
            </Field>
            <Button appearance="primary" icon={<CheckmarkCircleRegular />} onClick={() => check.mutate()} disabled={!onDate}>
              Contrôler
            </Button>
          </div>
          <div style={{ marginTop: 8 }}>
            <ApiErrorBar error={check.error} />
            {check.data ? (
              <Text weight="semibold" data-testid="posting-result">
                Comptabilisation possible au {formatDate(check.data.on_date)} : exercice {check.data.year}, période {check.data.period_number}{" "}
                ({check.data.period_name}), calendrier {check.data.calendar}.
              </Text>
            ) : null}
          </div>
        </section>
      </div>
    </>
  );
}
