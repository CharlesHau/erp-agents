import { Text, makeStyles, tokens } from "@fluentui/react-components";
import { WrenchRegular } from "@fluentui/react-icons";
import { useLocation } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { findNav, type TodoTask } from "../shell/navConfig";

const useStyles = makeStyles({
  box: { margin: "16px", padding: "32px", backgroundColor: tokens.colorNeutralBackground1, display: "flex", alignItems: "center", gap: "16px" },
});

export function ComingSoon({ task }: { task: TodoTask }) {
  const styles = useStyles();
  const nav = findNav(useLocation().pathname);
  return (
    <>
      <PageHeader title={nav?.item.label ?? "Écran"} />
      <div className={styles.box}>
        <WrenchRegular fontSize={32} />
        <div>
          <Text as="h2" size={500} weight="semibold" block>
            À venir ({task})
          </Text>
          <Text>Cet écran n'est pas encore disponible : il sera livré avec la tâche {task}.</Text>
        </div>
      </div>
    </>
  );
}
