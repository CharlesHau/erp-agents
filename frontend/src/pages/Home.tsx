import { Badge, Card, CardHeader, Spinner, Text, makeStyles, tokens } from "@fluentui/react-components";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { foundationApi } from "../api/foundation";
import { ApiErrorBar } from "../components/ApiErrorBar";
import { PageHeader } from "../components/PageHeader";
import { useEntity } from "../shell/EntityContext";
import { NAV_MODULES } from "../shell/navConfig";

const useStyles = makeStyles({
  body: { padding: "8px 16px 16px", display: "grid", gap: "16px", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))" },
  full: { gridColumn: "1 / -1" },
  links: { display: "flex", flexWrap: "wrap", gap: "8px", padding: "0 12px 12px" },
  link: { cursor: "pointer" },
  muted: { color: tokens.colorNeutralForeground3 },
});

/** Tableau de bord simple : entité courante, état de l'API, raccourcis. */
export function Home() {
  const styles = useStyles();
  const navigate = useNavigate();
  const { entity } = useEntity();
  const health = useQuery({ queryKey: ["health"], queryFn: foundationApi.health, retry: false });
  // Écran « par entité » : l'entité courante est transmise à l'API dans l'URL.
  const detail = useQuery({ queryKey: ["legal-entity", entity], queryFn: () => foundationApi.getLegalEntity(entity) });

  return (
    <>
      <PageHeader title="Accueil" crumb="Accueil" />
      <div className={styles.body}>
        <Card>
          <CardHeader header={<Text weight="semibold">Entité courante</Text>} />
          {detail.isLoading ? <Spinner size="tiny" /> : null}
          <ApiErrorBar error={detail.error} />
          {detail.data ? (
            <div data-testid="home-entity">
              <Text size={500} weight="semibold" block>
                {detail.data.code} — {detail.data.name}
              </Text>
              <Text className={styles.muted} block>
                Pays {detail.data.country_code} · devise comptable {detail.data.accounting_currency}
              </Text>
            </div>
          ) : null}
        </Card>
        <Card>
          <CardHeader header={<Text weight="semibold">État de l'API</Text>} />
          {health.isLoading ? <Spinner size="tiny" /> : null}
          {health.isError ? <Badge color="danger">Indisponible</Badge> : null}
          {health.data ? (
            <Badge color={health.data.status === "ok" ? "success" : "danger"} data-testid="health-badge">
              {health.data.status === "ok" ? "API et base de données opérationnelles" : "Dégradé"}
            </Badge>
          ) : null}
        </Card>
        {NAV_MODULES.map((m) => (
          <Card key={m.key} className={styles.full}>
            <CardHeader header={<Text weight="semibold">{m.label}</Text>} />
            <div className={styles.links}>
              {m.items.map((i) => (
                <Badge key={i.key} className={styles.link} appearance="outline" size="large" onClick={() => navigate(i.path)} role="link" tabIndex={0}>
                  {i.label}
                </Badge>
              ))}
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}
