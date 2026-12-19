import { NavCategory, NavCategoryItem, NavDrawer, NavDrawerBody, NavItem, NavSubItem, NavSubItemGroup, makeStyles } from "@fluentui/react-components";
import {
  BookRegular,
  BuildingRegular,
  HomeRegular,
  MoneyRegular,
  type FluentIcon,
} from "@fluentui/react-icons";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { filterNav, findNav, HOME_PATH, NAV_MODULES } from "./navConfig";
import { useNavState } from "./SearchContext";

const MODULE_ICONS: Record<string, FluentIcon> = {
  socle: BuildingRegular,
  "gl-param": BookRegular,
  "gl-saisie": MoneyRegular,
};

const useStyles = makeStyles({
  drawer: { height: "100%", width: "268px", flexShrink: 0 },
});

/** Volet de navigation repliable : modules et sous-sections, filtré par la recherche de la barre supérieure. */
export function NavPane() {
  const styles = useStyles();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { query, collapsed } = useNavState();
  const modules = filterNav(NAV_MODULES, query);
  const active = findNav(pathname);
  const searching = query.trim() !== "";
  const selected = pathname === HOME_PATH ? "home" : (active?.item.path ?? "");
  const [openCats, setOpenCats] = useState<string[]>(() => [active?.module.key ?? "socle"]);
  // Pendant une recherche, tous les modules ayant une entrée correspondante sont dépliés.
  const open = searching ? modules.map((m) => m.key) : openCats;

  return (
    <NavDrawer
      className={styles.drawer}
      type="inline"
      open={!collapsed}
      selectedValue={selected}
      openCategories={open}
      onNavCategoryItemToggle={(_, d) => {
        if (searching) return;
        const key = d.categoryValue;
        if (key === undefined) return;
        setOpenCats((cur) => (cur.includes(key) ? cur.filter((v) => v !== key) : [...cur, key]));
      }}
      multiple
      aria-label="Navigation"
    >
      <NavDrawerBody>
        {!searching ? (
          <NavItem value="home" icon={<HomeRegular />} onClick={() => navigate(HOME_PATH)}>
            Accueil
          </NavItem>
        ) : null}
        {modules.map((m) => {
          const Icon = MODULE_ICONS[m.key] ?? BookRegular;
          return (
            <NavCategory key={m.key} value={m.key}>
              <NavCategoryItem icon={<Icon />}>{m.label}</NavCategoryItem>
              <NavSubItemGroup>
                {m.items.map((i) => (
                  <NavSubItem key={i.key} value={i.path} onClick={() => navigate(i.path)}>
                    {i.label}
                  </NavSubItem>
                ))}
              </NavSubItemGroup>
            </NavCategory>
          );
        })}
        {searching && modules.length === 0 ? <div style={{ padding: 12 }}>Aucune entrée trouvée.</div> : null}
      </NavDrawerBody>
    </NavDrawer>
  );
}
