import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, installMockApi, type Handler, type MockResponse } from "../../test/mockApi";
import { renderApp } from "../../test/render";

const E = "/legal-entities/FR01";
type User = ReturnType<typeof userEvent.setup>;
/** Clique sur le bouton jusqu'à ouverture de la boîte de dialogue (animation Fluent lente sous charge). */
async function openDialog(user: User, name: string | RegExp): Promise<HTMLElement> {
  // Le cadre recrée l'écran tant que l'entité courante n'est pas chargée : on l'attend.
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Entité juridique courante" })).toHaveTextContent("FR01"));
  for (let i = 0; i < 3; i++) {
    await user.click(await screen.findByRole("button", { name }));
    try {
      return await screen.findByRole("dialog", {}, { timeout: 6000 });
    } catch {
      /* nouvel essai */
    }
  }
  return screen.findByRole("dialog");
}

const NORMALIZE = { normalizer: (s: string) => s };

const DIMS = ["Agence", "NatureReporting", "TypeMission", "LigneService", "NatureFlux", "Interco"].map((code, i) => ({
  code, name: code, display_order: i + 1, value_count: 3,
}));

function refRoutes(): Record<string, Handler | MockResponse> {
  return {
    ...baseRoutes(),
    [`GET ${E}/ledger`]: { body: { legal_entity: "FR01", chart_of_accounts: "PCG", fiscal_calendar: "FR", journal_sequence: null } },
    "GET /charts-of-accounts/PCG/main-accounts": {
      body: [
        { account_number: "530000", name: "Caisse" },
        { account_number: "706100", name: "Prestations de services" },
      ],
    },
    "GET /charts-of-accounts/PCG/main-accounts/706100/dimension-rules": {
      body: [
        { dimension: "Agence", rule: "REQUIRED", value: null, default_value: null, is_editable: true },
        { dimension: "TypeMission", rule: "REQUIRED", value: null, default_value: null, is_editable: true },
        { dimension: "Interco", rule: "OPTIONAL", value: null, default_value: "999", is_editable: true },
      ],
    },
    "GET /financial-dimensions": { body: DIMS },
    ...Object.fromEntries(
      DIMS.map((d) => [`GET /financial-dimensions/${d.code}/values`, { body: [{ dimension: d.code, value: "PAR", name: "Paris", is_header: false, is_active: true }] }]),
    ),
    [`GET ${E}/journal-names`]: { body: [{ code: "OD", description: "Opérations diverses", journal_type: "GENERAL", voucher_sequence: "OD", is_active: true }] },
  };
}

interface FakeLine {
  line_number: number; accounting_date: string; voucher_group: string | null; account: string; account_name: string;
  display_value: string; dimensions: { dimension: string; value: string | null; source: string | null }[];
  description: string | null; currency: string; debit: string | null; credit: string | null;
  reversal_date: string | null; proj_id: string | null; worker: string | null; quantity: string | null;
}

function journal(lines: FakeLine[], status = "DRAFT") {
  return {
    journal_number: "OD-J1", journal_name: "OD", description: "Test", status, posted_at: null, line_count: lines.length, lines,
    summary: lines.length ? [{ voucher_group: "G1", currency: "EUR", total_debit: "1000.50", total_credit: "0.00", difference: "1000.50" }] : [],
  };
}

const VOUCHER = {
  voucher: "OD00001", provisional: false, accounting_date: "2026-01-15", period: { fiscal_year: "FY2026", number: 1 },
  journal_name: "OD", journal_number: "OD-J1", transaction_type: "GENERAL", posted_at: "2026-01-15T10:00:00Z",
  reversed_by: null, reverses: null,
  lines: [
    { line_number: 1, account: "530000", display_value: "530000-----", currency: "EUR", transaction_amount: "1000.5", exchange_rate: "1", accounting_amount: "1000.50", text: null },
    { line_number: 2, account: "706100", display_value: "706100-PAR", currency: "EUR", transaction_amount: "-1000.5", exchange_rate: "1", accounting_amount: "-1000.50", text: null },
  ],
};

function line(n: number, over: Partial<FakeLine>): FakeLine {
  return {
    line_number: n, accounting_date: "2026-01-15", voucher_group: "G1", account: "530000", account_name: "Caisse", display_value: "530000", dimensions: [],
    description: null, currency: "EUR", debit: null, credit: null, reversal_date: null, proj_id: null, worker: null, quantity: null, ...over,
  };
}

describe("saisie d'un journal (critère 1)", () => {
  it("crée un journal, saisit deux lignes avec dimensions dérivées/par défaut, valide, ouvre la pièce et la contre-passe", async () => {
    const lines: FakeLine[] = [];
    let status = "DRAFT";
    const voucherReversed = { ...VOUCHER, voucher: "OD00002", reverses: "OD00001" };
    const api = installMockApi({
      ...refRoutes(),
      [`POST ${E}/journals`]: ({ body }) => ({ status: 201, body: { journal_number: "OD-J1", journal_name: (body as { journal_name: string }).journal_name, description: "Test", status: "DRAFT", posted_at: null, line_count: 0 } }),
      [`GET ${E}/journals`]: { body: [] },
      [`GET ${E}/journals/OD-J1`]: () => ({ body: journal(lines, status) }),
      [`POST ${E}/journals/OD-J1/lines`]: ({ body }) => {
        const b = body as { account: string; debit: string | null; credit: string | null; dimensions: Record<string, string> };
        const n = lines.length + 1;
        const l =
          b.account === "530000"
            ? line(n, { debit: b.debit })
            : line(n, {
                account: "706100", account_name: "Prestations de services", credit: b.credit,
                dimensions: [
                  { dimension: "Agence", value: "PAR", source: "ENTERED" },
                  { dimension: "TypeMission", value: "AUD", source: "ENTERED" },
                  { dimension: "LigneService", value: "AUDIT", source: "DERIVED" },
                  { dimension: "Interco", value: "999", source: "DEFAULT" },
                ],
              });
        lines.push(l);
        return { status: 201, body: l };
      },
      [`POST ${E}/journals/OD-J1/post`]: ({ query }) => {
        if (query.get("dry_run") !== "true") status = "POSTED";
        return { body: { journal_number: "OD-J1", status, dry_run: query.get("dry_run") === "true", vouchers: [VOUCHER] } };
      },
      [`GET ${E}/vouchers/OD00001`]: () => ({ body: VOUCHER }),
      [`POST ${E}/vouchers/OD00001/reverse`]: { body: voucherReversed },
      [`GET ${E}/vouchers/OD00002`]: { body: voucherReversed },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux");

    // Nouveau journal : choix du nom de journal et description.
    const dialog = await openDialog(user, "Nouveau");
    await user.selectOptions(await within(dialog).findByLabelText("Nom de journal du nouveau journal"), "OD");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(api.callsTo("POST", `${E}/journals`)).toHaveLength(1));
    expect(api.callsTo("POST", `${E}/journals`)[0]?.body).toEqual({ journal_name: "OD", description: null });
    expect(await screen.findByRole("heading", { name: "Journal OD-J1" })).toBeInTheDocument();

    // Ligne 1 : 530000 au débit (saisie au clavier, validée par Entrée).
    const date = await screen.findByLabelText("Date");
    await user.type(date, "15/01/2026");
    await user.type(screen.getByLabelText("Compte"), "530000");
    await user.type(screen.getByLabelText("Débit"), "1 000,50{Enter}");
    await waitFor(() => expect(api.callsTo("POST", `${E}/journals/OD-J1/lines`)).toHaveLength(1));
    expect(api.callsTo("POST", `${E}/journals/OD-J1/lines`)[0]?.body).toMatchObject({
      accounting_date: "2026-01-15", account: "530000", currency: "EUR", debit: "1000.50", credit: null,
    });

    // Ligne 2 : la date est reportée ; les règles du compte s'affichent, un champ par dimension.
    await waitFor(() => expect(screen.getByLabelText("Date")).toHaveValue("15/01/2026"));
    await user.type(screen.getByLabelText("Compte"), "706100");
    expect(await screen.findByTestId("account-rules")).toHaveTextContent("Interco = Facultatif, défaut 999");
    expect(screen.getByLabelText("Segment Agence")).toHaveAttribute("placeholder", "Obligatoire");
    expect(screen.getByLabelText("Segment Agence")).toHaveAttribute("list", "dl-dim-Agence");
    await user.type(screen.getByLabelText("Segment Agence"), "PAR");
    await user.type(screen.getByLabelText("Segment TypeMission"), "AUD");
    await user.type(screen.getByLabelText("Crédit"), "1000,50{Enter}");
    await waitFor(() => expect(api.callsTo("POST", `${E}/journals/OD-J1/lines`)).toHaveLength(2));
    expect(api.callsTo("POST", `${E}/journals/OD-J1/lines`)[1]?.body).toMatchObject({
      account: "706100", dimensions: { Agence: "PAR", TypeMission: "AUD" }, credit: "1000.50",
    });

    // Valeurs dérivée et par défaut renvoyées par l'API, avec leur provenance.
    const grid = await screen.findByRole("grid", { name: "Lignes du journal" });
    await within(grid).findByText("AUDIT");
    expect(within(grid).getByText("dérivée")).toBeInTheDocument();
    expect(within(grid).getByText("999")).toBeInTheDocument();
    expect(within(grid).getByText("défaut")).toBeInTheDocument();
    expect(within(grid).getAllByText("1\u202f000,50", NORMALIZE)).toHaveLength(2); // débit ligne 1, crédit ligne 2
    expect(within(screen.getByTestId("journal-totals")).getAllByText("1\u202f000,50", NORMALIZE).length).toBeGreaterThan(0);

    // Validation : numéros de pièce attribués avec lien.
    await user.click(within(await openDialog(user, "Valider")).getByRole("button", { name: "Valider" }));
    const result = await screen.findByTestId("posting-result");
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`).at(-1)?.query.get("dry_run")).toBe("false");
    await user.click(within(result).getByRole("link", { name: "OD00001" }));

    // Pièce : lignes avec montants et taux ; contre-passation.
    expect(await screen.findByRole("heading", { name: "Pièce OD00001" })).toBeInTheDocument();
    expect((await screen.findAllByText("-1\u202f000,50", NORMALIZE)).length).toBe(2); // montants transaction et comptable
    const rev = await openDialog(user, "Contre-passer");
    await user.type(within(rev).getByLabelText("Date de contre-passation"), "31/01/2026");
    await user.type(within(rev).getByLabelText("Texte de la contre-passation"), "Annulation");
    await user.click(within(rev).getByRole("button", { name: "Contre-passer" }));
    await waitFor(() => expect(api.callsTo("POST", `${E}/vouchers/OD00001/reverse`)).toHaveLength(1));
    expect(api.callsTo("POST", `${E}/vouchers/OD00001/reverse`)[0]?.body).toEqual({ accounting_date: "2026-01-31", journal_name: null, text: "Annulation" });
    expect(await screen.findByRole("heading", { name: "Pièce OD00002" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "OD00001" })).toBeInTheDocument(); // « contre-passe »
  }, 30000);
});

describe("erreurs de l'API (critères 2 et 3)", () => {
  it("affiche les erreurs RG au niveau de la ligne et du segment", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([]) },
      [`POST ${E}/journals/OD-J1/lines`]: {
        status: 422,
        body: {
          errors: [
            { code: "RG-11", message: "Compte 706100 : la dimension TypeMission est obligatoire.", field: "TypeMission" },
            { code: "RG-13", message: "L'agence LYO n'est pas autorisée pour l'entité FR01.", field: "Agence" },
          ],
        },
      },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await user.type(await screen.findByLabelText("Date"), "15/01/2026");
    await user.type(screen.getByLabelText("Compte"), "706100");
    await user.type(screen.getByLabelText("Segment Agence"), "LYO");
    await user.type(screen.getByLabelText("Crédit"), "10{Enter}");
    await waitFor(() => expect(api.callsTo("POST", `${E}/journals/OD-J1/lines`)).toHaveLength(1));
    const errs = await screen.findByTestId("line-errors");
    expect(within(errs).getByText("Nouvelle ligne")).toBeInTheDocument();
    expect(within(errs).getByText(/la dimension TypeMission est obligatoire/)).toBeInTheDocument();
    expect(within(errs).getByText(/L'agence LYO n'est pas autorisée/)).toBeInTheDocument();
    // Seuls les segments concernés sont en erreur ; la ligne reste en cours de saisie.
    expect(screen.getByLabelText("Segment TypeMission")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Segment Agence")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Segment Interco")).toHaveAttribute("aria-invalid", "false");
    expect(screen.getByLabelText("Crédit")).toHaveAttribute("aria-invalid", "false");
    expect(screen.getByLabelText("Segment Agence")).toHaveValue("LYO");
  });

  it("la simulation affiche toutes les erreurs par ligne sans rien valider", async () => {
    const lines = [line(1, { debit: "1000.50" }), line(2, { account: "706100", credit: "900.00" })];
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal(lines) },
      [`POST ${E}/journals/OD-J1/post`]: {
        status: 422,
        body: {
          errors: [
            { code: "RG-01", message: "[pièce G1] la pièce n'est pas équilibrée en EUR (écart 100,50).", field: null },
            { code: "RG-11", message: "[pièce G1, ligne 2] Compte 706100 : la dimension TypeMission est obligatoire.", field: "TypeMission" },
          ],
        },
      },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await screen.findByRole("grid", { name: "Lignes du journal" });
    await user.click(await screen.findByRole("button", { name: "Simuler la validation" }));
    const errs = await screen.findByTestId("line-errors");
    expect(within(errs).getByText("Ligne 2")).toBeInTheDocument();
    expect(within(errs).getByText(/la dimension TypeMission est obligatoire/)).toBeInTheDocument();
    // Erreur de pièce (sans ligne) : barre d'erreurs.
    expect(within(await screen.findByTestId("api-error-bar")).getByText(/n'est pas équilibrée/)).toBeInTheDocument();
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`)).toHaveLength(1);
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`)[0]?.query.get("dry_run")).toBe("true");
    expect(screen.queryByTestId("posting-result")).toBeNull();
  });

  it("rattache les erreurs aux lignes par line_number, même sans préfixe texte", async () => {
    const lines = [line(1, { debit: "1000.50" }), line(2, { account: "706100", credit: "900.00" })];
    installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal(lines) },
      [`POST ${E}/journals/OD-J1/post`]: {
        status: 422,
        body: {
          errors: [
            { code: "RG-01", message: "Pièce déséquilibrée.", field: null, voucher_group: "G1" },
            { code: "RG-11", message: "Message sans préfixe de ligne.", field: "TypeMission", line_number: 2, voucher_group: "G1" },
          ],
        },
      },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await screen.findByRole("grid", { name: "Lignes du journal" });
    await user.click(await screen.findByRole("button", { name: "Simuler la validation" }));
    const errs = await screen.findByTestId("line-errors");
    expect(within(errs).getByText("Ligne 2")).toBeInTheDocument();
    expect(within(errs).getByText(/Message sans préfixe de ligne/)).toBeInTheDocument();
    // L'erreur de pièce (sans line_number) reste dans la barre générale.
    expect(within(await screen.findByTestId("api-error-bar")).getByText(/Pièce déséquilibrée/)).toBeInTheDocument();
  });

  it("la simulation réussie annonce les pièces prévisionnelles sans valider", async () => {
    const lines = [line(1, { debit: "1000.50" })];
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal(lines) },
      [`POST ${E}/journals/OD-J1/post`]: { body: { journal_number: "OD-J1", status: "DRAFT", dry_run: true, vouchers: [{ ...VOUCHER, voucher: "OD00007", provisional: false }] } },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await user.click(await screen.findByRole("button", { name: "Simuler la validation" }));
    const res = await screen.findByTestId("posting-result");
    expect(res).toHaveTextContent("Simulation réussie");
    expect(within(res).getByText(/Numéros non définitifs \(simulation\)/)).toBeInTheDocument(); // même sans `provisional`
    expect(within(res).queryByRole("link", { name: "OD00007" })).toBeNull();
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`).every((c) => c.query.get("dry_run") === "true")).toBe(true);
  });
});

describe("extournes planifiées (critère 4)", () => {
  it("liste les extournes à une date et les exécute", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/scheduled-reversals`]: ({ query }) => ({
        body: [{ voucher: "OD00001", accounting_date: "2026-01-31", reversal_date: "2026-02-01", journal_name: "OD" }].filter(() => query.get("up_to") !== ""),
      }),
      [`POST ${E}/scheduled-reversals/run`]: ({ body }) => ({
        body: {
          up_to: (body as { up_to: string }).up_to, dry_run: false, pending: [],
          created: [{ ...VOUCHER, voucher: "OD00009", reverses: "OD00001" }],
          refused: [{ voucher: "OD00002", reversal_date: "2026-02-01", violations: [{ code: "RG-03", message: "Période fermée.", field: null }] }],
        },
      }),
    });
    const user = userEvent.setup();
    renderApp("/gl/extournes");
    expect(await screen.findByText("01/02/2026")).toBeInTheDocument();
    expect(api.callsTo("GET", `${E}/scheduled-reversals`)[0]?.query.get("up_to")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    const date = screen.getByLabelText("Date limite");
    await user.clear(date);
    await user.type(date, "28/02/2026");
    const dlg = await openDialog(user, "Exécuter les extournes jusqu'au 28/02/2026");
    expect(dlg).toHaveTextContent("jusqu'au 28/02/2026");
    expect(dlg).toHaveTextContent("1 extourne affichée serait concernée");
    await user.click(within(dlg).getByRole("button", { name: "Exécuter" }));
    const res = await screen.findByTestId("run-result");
    expect(api.callsTo("POST", `${E}/scheduled-reversals/run`)[0]?.body).toEqual({ up_to: "2026-02-28" });
    expect(within(res).getByRole("link", { name: "OD00009" })).toBeInTheDocument();
    expect(within(res).getByText(/Période fermée/)).toBeInTheDocument();
  });
});

describe("confirmation des extournes", () => {
  it("annuler n'exécute rien", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/scheduled-reversals`]: { body: [] },
    });
    const user = userEvent.setup();
    renderApp("/gl/extournes");
    const dlg = await openDialog(user, /Exécuter les extournes jusqu'au/);
    expect(dlg).toHaveTextContent("0 extourne affichée serait concernée");
    await user.click(within(dlg).getByRole("button", { name: "Annuler" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.callsTo("POST", `${E}/scheduled-reversals/run`)).toHaveLength(0);
  });
});

describe("écritures et pièces", () => {
  it("liste les écritures avec les filtres de l'API et ouvre la pièce", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/general-journal-entries`]: { body: [VOUCHER] },
      [`GET ${E}/vouchers/OD00001`]: { body: VOUCHER },
    });
    const user = userEvent.setup();
    renderApp("/gl/ecritures");
    expect(await screen.findByRole("link", { name: "OD00001" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Compte"), "706100");
    await waitFor(() => expect(api.callsTo("GET", `${E}/general-journal-entries`).at(-1)?.query.get("account")).toBe("706100"));
    await user.type(screen.getByLabelText("Date de début"), "01/01/2026");
    await waitFor(() => expect(api.callsTo("GET", `${E}/general-journal-entries`).at(-1)?.query.get("from_date")).toBe("2026-01-01"));
    await user.click(screen.getByText("15/01/2026"));
    expect(await screen.findByRole("heading", { name: "Pièce OD00001" })).toBeInTheDocument();
  });

  it("affiche la date d'extourne de la pièce validée", async () => {
    const withRev = { ...VOUCHER, reversal_date: "2026-08-01", lines: VOUCHER.lines.map((l) => ({ ...l, reversal_date: "2026-08-01" })) };
    installMockApi({ ...refRoutes(), [`GET ${E}/vouchers/OD00001`]: { body: withRev } });
    renderApp("/gl/pieces/OD00001");
    const header = await screen.findByLabelText("En-tête de la pièce");
    expect(within(header).getByText("Date d'extourne")).toBeInTheDocument();
    expect(within(header).getByText("01/08/2026")).toBeInTheDocument();
    expect(screen.getAllByText("01/08/2026").length).toBeGreaterThanOrEqual(3); // en-tête + 2 lignes
  });

  it("recherche une pièce par son numéro", async () => {
    installMockApi({ ...refRoutes(), [`GET ${E}/vouchers/OD00001`]: { body: VOUCHER } });
    const user = userEvent.setup();
    renderApp("/gl/pieces");
    await user.type(await screen.findByLabelText("Numéro de pièce"), "od00001");
    await user.click(screen.getByRole("button", { name: "Ouvrir la pièce" }));
    expect(await screen.findByRole("heading", { name: "Pièce OD00001" })).toBeInTheDocument();
  });
});

describe("réserves de la revue comptable", () => {
  it("la validation demande confirmation ; annuler ne valide rien", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([line(1, { debit: "5.00" })]) },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    const confirm = await openDialog(user, "Valider");
    expect(confirm).toHaveTextContent("Valider le journal OD-J1 ? Les pièces seront définitives ; seule une contre-passation permettra de corriger.");
    await user.click(within(confirm).getByRole("button", { name: "Annuler" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`)).toHaveLength(0);
  });

  it("rattache aussi les erreurs « [ligne N] » à la ligne", async () => {
    installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([line(1, { debit: "5.00" }), line(2, { debit: "6.00" })]) },
      [`POST ${E}/journals/OD-J1/post`]: { status: 422, body: { errors: [{ code: "RG-02", message: "[ligne 2] ni débit ni crédit.", field: "debit" }] } },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await user.click(await screen.findByRole("button", { name: "Simuler la validation" }));
    const errs = await screen.findByTestId("line-errors");
    expect(within(errs).getByText("Ligne 2")).toBeInTheDocument();
    expect(screen.queryByTestId("api-error-bar")).toBeNull();
  });

  it("« Simuler d'abord » dans la confirmation lance une simulation", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([line(1, { debit: "5.00" })]) },
      [`POST ${E}/journals/OD-J1/post`]: { body: { journal_number: "OD-J1", status: "DRAFT", dry_run: true, vouchers: [VOUCHER] } },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await user.click(within(await openDialog(user, "Valider")).getByRole("button", { name: "Simuler d'abord" }));
    await screen.findByTestId("posting-result");
    expect(api.callsTo("POST", `${E}/journals/OD-J1/post`)[0]?.query.get("dry_run")).toBe("true");
  });

  it("préremplit débit et crédit avec la chaîne brute de l'API à la modification", async () => {
    installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([line(1, { debit: "12.3456" })]) },
    });
    const user = userEvent.setup();
    renderApp("/gl/journaux/OD-J1");
    await user.click(await screen.findByRole("button", { name: "Modifier la ligne 1" }));
    expect(screen.getByLabelText("Débit")).toHaveValue("12.3456");
  });

  it("bloque la contre-passation si la date n'est pas reconnue ; une date vide reste permise", async () => {
    const api = installMockApi({
      ...refRoutes(),
      [`GET ${E}/vouchers/OD00001`]: { body: VOUCHER },
      [`POST ${E}/vouchers/OD00001/reverse`]: { body: { ...VOUCHER, voucher: "OD00002", reverses: "OD00001" } },
      [`GET ${E}/vouchers/OD00002`]: { body: { ...VOUCHER, voucher: "OD00002", reverses: "OD00001" } },
    });
    const user = userEvent.setup();
    renderApp("/gl/pieces/OD00001");
    const dlg = await openDialog(user, "Contre-passer");
    expect(dlg).toHaveTextContent("date par défaut de l'API");
    await user.type(within(dlg).getByLabelText("Date de contre-passation"), "31/13");
    expect(await within(dlg).findByText(/Date non reconnue/)).toBeInTheDocument();
    expect(within(dlg).getByRole("button", { name: "Contre-passer" })).toBeDisabled();
    await user.clear(within(dlg).getByLabelText("Date de contre-passation"));
    await user.click(within(dlg).getByRole("button", { name: "Contre-passer" }));
    await waitFor(() => expect(api.callsTo("POST", `${E}/vouchers/OD00001/reverse`)).toHaveLength(1));
    expect(api.callsTo("POST", `${E}/vouchers/OD00001/reverse`)[0]?.body).toMatchObject({ accounting_date: null });
  });

  it("le changement d'entité ramène à la liste des journaux et à la recherche de pièce", async () => {
    installMockApi({
      ...refRoutes(),
      [`GET ${E}/journals/OD-J1`]: { body: journal([]) },
      [`GET ${E}/vouchers/OD00001`]: { body: VOUCHER },
      "GET /legal-entities/BE01/journals": { body: [] },
    });
    const user = userEvent.setup();
    const switchTo = async () => {
      await user.click(await screen.findByRole("combobox", { name: "Entité juridique courante" }));
      await user.click(await screen.findByRole("option", { name: /BE01/ }));
    };
    const first = renderApp("/gl/journaux/OD-J1");
    await screen.findByLabelText("Date");
    await user.type(screen.getByLabelText("Compte"), "7061"); // saisie en cours
    await switchTo();
    expect(await screen.findByRole("heading", { name: "Journaux généraux" })).toBeInTheDocument();
    first.unmount();
    window.localStorage.clear();

    renderApp("/gl/pieces/OD00001");
    await screen.findByRole("heading", { name: "Pièce OD00001" });
    await switchTo();
    expect(await screen.findByRole("heading", { name: "Pièces validées" })).toBeInTheDocument();
  });
});
