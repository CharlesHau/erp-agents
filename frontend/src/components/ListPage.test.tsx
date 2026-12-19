import { FluentProvider, webLightTheme } from "@fluentui/react-components";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { ColumnDef } from "./DataTable";
import { ListPage } from "./ListPage";

interface Line {
  id: string;
  date: string;
  label: string;
  debit: string;
}
const rows: Line[] = [
  { id: "1", date: "2026-08-15", label: "Honoraires", debit: "1234567.5" },
  { id: "2", date: "2026-08-31", label: "Loyer", debit: "80" },
];
const columns: ColumnDef<Line>[] = [
  { id: "date", header: "Date", type: "date", accessor: (r) => r.date },
  { id: "label", header: "Libellé", accessor: (r) => r.label },
  { id: "debit", header: "Débit", type: "amount", accessor: (r) => r.debit },
];

describe("ListPage / DataTable (colonnes typées)", () => {
  it("formate montants et dates, filtre et ouvre une ligne", async () => {
    const onRowClick = vi.fn();
    const user = userEvent.setup();
    render(
      <FluentProvider theme={webLightTheme}>
        <MemoryRouter>
          <ListPage title="Lignes" columns={columns} rows={rows} getRowId={(r) => r.id} onRowClick={onRowClick} />
        </MemoryRouter>
      </FluentProvider>,
    );
    expect(screen.getByText("15/08/2026")).toBeInTheDocument();
    expect(screen.getByText("1\u202f234\u202f567,50", { normalizer: (s) => s })).toBeInTheDocument();
    expect(screen.getByText("80,00")).toBeInTheDocument();
    await user.click(screen.getByText("Loyer"));
    expect(onRowClick).toHaveBeenCalledWith(rows[1]);
    await user.type(screen.getByLabelText("Filtre rapide"), "honor");
    expect(screen.queryByText("Loyer")).toBeNull();
  });
});
