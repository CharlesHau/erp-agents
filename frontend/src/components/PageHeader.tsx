import { Text, makeStyles, tokens } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { Breadcrumbs } from "./Breadcrumbs";

const useStyles = makeStyles({
  title: { padding: "0 16px 8px", display: "flex", alignItems: "baseline", gap: "12px" },
  subtitle: { color: tokens.colorNeutralForeground3 },
});

export function PageHeader({ title, subtitle, crumb }: { title: string; subtitle?: ReactNode; crumb?: string }) {
  const styles = useStyles();
  return (
    <>
      <Breadcrumbs current={crumb} />
      <div className={styles.title}>
        <Text as="h1" size={600} weight="semibold" style={{ margin: 0 }}>
          {title}
        </Text>
        {subtitle ? <Text className={styles.subtitle}>{subtitle}</Text> : null}
      </div>
    </>
  );
}
