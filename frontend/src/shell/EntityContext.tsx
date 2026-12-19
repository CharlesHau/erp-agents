import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { foundationApi, type LegalEntity } from "../api/foundation";

export const ENTITY_STORAGE_KEY = "erp.entite-courante";
export const DEFAULT_ENTITY = "FR01";

interface EntityContextValue {
  /** Code de l'entité juridique courante, utilisé par tous les écrans par entité. */
  entity: string;
  entities: LegalEntity[];
  current: LegalEntity | undefined;
  setEntity: (code: string) => void;
  isLoading: boolean;
  error: unknown;
}

const EntityContext = createContext<EntityContextValue | null>(null);

function readStored(): string {
  try {
    return window.localStorage.getItem(ENTITY_STORAGE_KEY) ?? DEFAULT_ENTITY;
  } catch {
    return DEFAULT_ENTITY;
  }
}

export function EntityProvider({ children }: { children: ReactNode }) {
  const [stored, setStored] = useState<string>(readStored);
  const query = useQuery({
    queryKey: ["legal-entities", { active: true }],
    queryFn: () => foundationApi.listLegalEntities(true),
  });
  const entities = useMemo(() => query.data ?? [], [query.data]);

  // Le choix mémorisé n'est conservé que s'il figure parmi les entités actives.
  const entity = useMemo(() => {
    if (entities.length === 0 || entities.some((e) => e.code === stored)) return stored;
    return entities.find((e) => e.code === DEFAULT_ENTITY)?.code ?? entities[0]?.code ?? stored;
  }, [entities, stored]);

  const setEntity = useCallback((code: string) => {
    setStored(code);
    try {
      window.localStorage.setItem(ENTITY_STORAGE_KEY, code);
    } catch {
      /* stockage indisponible : le choix reste valable pour la session */
    }
  }, []);

  const value = useMemo<EntityContextValue>(
    () => ({
      entity,
      entities,
      current: entities.find((e) => e.code === entity),
      setEntity,
      isLoading: query.isLoading,
      error: query.error,
    }),
    [entity, entities, setEntity, query.isLoading, query.error],
  );
  return <EntityContext.Provider value={value}>{children}</EntityContext.Provider>;
}

export function useEntity(): EntityContextValue {
  const ctx = useContext(EntityContext);
  if (!ctx) throw new Error("useEntity doit être utilisé dans <EntityProvider>.");
  return ctx;
}
