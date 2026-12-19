import { Button, Text, makeStyles } from "@fluentui/react-components";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";

const useStyles = makeStyles({ box: { padding: "16px", display: "flex", flexDirection: "column", gap: "12px", alignItems: "flex-start" } });

export function NotFound() {
  const styles = useStyles();
  const navigate = useNavigate();
  return (
    <>
      <PageHeader title="Page introuvable" crumb="Page introuvable" />
      <div className={styles.box}>
        <Text>L'adresse demandée n'existe pas.</Text>
        <Button appearance="primary" onClick={() => navigate("/")}>
          Retour à l'accueil
        </Button>
      </div>
    </>
  );
}
