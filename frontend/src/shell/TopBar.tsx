import { Button, Dropdown, FluentProvider, Input, Option, Text, makeStyles, webDarkTheme } from "@fluentui/react-components";
import { NavigationRegular, SearchRegular } from "@fluentui/react-icons";
import { useNavigate } from "react-router-dom";
import { useEntity } from "./EntityContext";
import { useNavState } from "./SearchContext";

const useStyles = makeStyles({
  bar: {
    height: "48px",
    display: "flex",
    alignItems: "center",
    gap: "12px",
    padding: "0 12px",
    backgroundColor: "#1f2d3d",
    color: "#ffffff",
    flexShrink: 0,
  },
  brand: { cursor: "pointer", fontWeight: 600, letterSpacing: "0.2px" },
  search: { width: "min(360px, 30vw)", marginLeft: "16px" },
  spacer: { flexGrow: 1 },
  entity: { minWidth: "220px" },
});

/** Barre supérieure sombre : application, recherche de navigation, sélecteur d'entité juridique. */
export function TopBar() {
  const styles = useStyles();
  const navigate = useNavigate();
  const { query, setQuery, collapsed, setCollapsed } = useNavState();
  const { entity, entities, setEntity, isLoading } = useEntity();
  const current = entities.find((e) => e.code === entity);
  return (
    <FluentProvider theme={webDarkTheme} className={styles.bar} style={{ backgroundColor: "#1f2d3d" }}>
      <Button
        appearance="transparent"
        icon={<NavigationRegular />}
        aria-label={collapsed ? "Afficher le volet de navigation" : "Replier le volet de navigation"}
        onClick={() => setCollapsed(!collapsed)}
      />
      <Text className={styles.brand} size={400} onClick={() => navigate("/")}>
        ERP Agents
      </Text>
      <Input
        className={styles.search}
        size="small"
        contentBefore={<SearchRegular />}
        placeholder="Rechercher dans le menu"
        aria-label="Rechercher dans le menu"
        value={query}
        onChange={(_, d) => setQuery(d.value)}
      />
      <span className={styles.spacer} />
      <Text size={200}>Entité juridique</Text>
      <Dropdown
        className={styles.entity}
        size="small"
        aria-label="Entité juridique courante"
        disabled={isLoading && entities.length === 0}
        value={current ? `${current.code} — ${current.name}` : entity}
        selectedOptions={[entity]}
        onOptionSelect={(_, d) => d.optionValue && setEntity(d.optionValue)}
      >
        {entities.map((e) => (
          <Option key={e.code} value={e.code} text={`${e.code} — ${e.name}`}>
            {e.code} — {e.name}
          </Option>
        ))}
      </Dropdown>
    </FluentProvider>
  );
}
