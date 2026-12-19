import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

interface NavState {
  query: string;
  setQuery: (q: string) => void;
  collapsed: boolean;
  setCollapsed: (c: boolean) => void;
}

const Ctx = createContext<NavState | null>(null);

export function NavStateProvider({ children }: { children: ReactNode }) {
  const [query, setQuery] = useState("");
  const [collapsed, setCollapsed] = useState(false);
  const value = useMemo(() => ({ query, setQuery, collapsed, setCollapsed }), [query, collapsed]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useNavState(): NavState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useNavState doit être utilisé dans <NavStateProvider>.");
  return ctx;
}
