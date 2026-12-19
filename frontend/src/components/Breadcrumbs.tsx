import { Breadcrumb, BreadcrumbButton, BreadcrumbDivider, BreadcrumbItem, makeStyles } from "@fluentui/react-components";
import { Fragment } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { findNav, HOME_PATH } from "../shell/navConfig";

const useStyles = makeStyles({ root: { padding: "8px 16px 0" } });

/** Fil d'Ariane : Accueil > Module > Écran > (code de l'enregistrement). */
export function Breadcrumbs({ current }: { current?: string }) {
  const styles = useStyles();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const nav = findNav(pathname);
  const crumbs: { label: string; path?: string }[] = [{ label: "Accueil", path: HOME_PATH }];
  if (pathname === HOME_PATH) {
    crumbs.length = 1;
  } else if (nav) {
    crumbs.push({ label: nav.module.label });
    const isDetail = pathname !== nav.item.path;
    crumbs.push({ label: nav.item.label, path: isDetail ? nav.item.path : undefined });
    if (isDetail) crumbs.push({ label: current ?? decodeURIComponent(pathname.slice(nav.item.path.length + 1)) });
  } else if (current) {
    crumbs.push({ label: current });
  }
  return (
    <Breadcrumb className={styles.root} aria-label="Fil d'Ariane" size="small">
      {crumbs.map((c, i) => (
        <Fragment key={`${c.label}-${i}`}>
          {i > 0 ? <BreadcrumbDivider /> : null}
          <BreadcrumbItem>
            <BreadcrumbButton current={i === crumbs.length - 1} onClick={c.path ? () => navigate(c.path as string) : undefined}>
              {c.label}
            </BreadcrumbButton>
          </BreadcrumbItem>
        </Fragment>
      ))}
    </Breadcrumb>
  );
}
