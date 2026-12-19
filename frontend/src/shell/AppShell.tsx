import { makeStyles, tokens } from "@fluentui/react-components";
import { Outlet } from "react-router-dom";
import { AppToaster } from "../components/notifications";
import { NavPane } from "./NavPane";
import { NavStateProvider } from "./SearchContext";
import { TopBar } from "./TopBar";

const useStyles = makeStyles({
  root: { height: "100vh", display: "flex", flexDirection: "column", backgroundColor: tokens.colorNeutralBackground2 },
  main: { display: "flex", flexGrow: 1, minHeight: 0 },
  content: { flexGrow: 1, overflowY: "auto", minWidth: 0, display: "flex", flexDirection: "column" },
});

/** Cadre de l'application : barre supérieure, volet de navigation, zone de contenu. */
export function AppShell() {
  const styles = useStyles();
  return (
    <NavStateProvider>
      <div className={styles.root}>
        <TopBar />
        <div className={styles.main}>
          <NavPane />
          <main className={styles.content}>
            <Outlet />
          </main>
        </div>
      </div>
      <AppToaster />
    </NavStateProvider>
  );
}
