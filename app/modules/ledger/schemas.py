from pydantic import BaseModel, ConfigDict


class ChartOfAccountsCreate(BaseModel):
    code: str
    name: str


class ChartOfAccountsOut(BaseModel):
    code: str
    name: str
    account_count: int


class MainAccountCreate(BaseModel):
    """`account_class` and `is_statistical` are declared only so they can be refused
    (REF-INVALID): they are computed from the number and the type."""

    account_number: str
    name: str
    account_type: str
    origin: str | None = None
    reporting_nature: str | None = None
    allow_manual_entry: bool = True
    is_control_account: bool = False
    party_group_code: str | None = None
    is_bank: bool = False
    is_fixed_asset: bool = False
    requires_reversal_date: bool = False
    must_be_zero_at_closing: bool = False
    posting_event: str | None = None
    is_active: bool = True
    account_class: str | None = None
    is_statistical: bool | None = None


class MainAccountPatch(BaseModel):
    """Only name, is_active and allow_manual_entry are modifiable (account set-up,
    CTL-07, decision of 18/12/2026); any other field sent (kept in `model_extra`) is
    refused with REF-INVALID."""

    model_config = ConfigDict(extra="allow")

    name: str | None = None
    is_active: bool | None = None
    allow_manual_entry: bool | None = None


class MainAccountOut(BaseModel):
    chart_of_accounts: str
    account_number: str
    account_class: str
    name: str
    account_type: str
    origin: str | None
    reporting_nature: str | None
    allow_manual_entry: bool
    is_control_account: bool
    party_group_code: str | None
    is_bank: bool
    is_fixed_asset: bool
    requires_reversal_date: bool
    must_be_zero_at_closing: bool
    is_statistical: bool
    posting_event: str | None
    is_active: bool


class ReportingNatureOut(BaseModel):
    code: str
    name: str
    is_header: bool
    parent: str | None
    excluded_from_financial_statements: bool


class ReportingNatureTreeOut(ReportingNatureOut):
    """Top-level node: a header with its detail natures, or a detail nature without header."""

    children: list[ReportingNatureOut]


class ReportingNatureDetailOut(ReportingNatureOut):
    chart_of_accounts: str | None
    main_accounts: list[MainAccountOut]


class LedgerPut(BaseModel):
    chart_of_accounts: str
    fiscal_calendar: str


class LedgerOut(BaseModel):
    legal_entity: str
    chart_of_accounts: str
    fiscal_calendar: str


class FinancialDimensionOut(BaseModel):
    code: str
    name: str
    display_order: int
    value_count: int


class DimensionValueCreate(BaseModel):
    value: str
    name: str
    attributes: dict | None = None
    derived_value: str | None = None
    legal_entities: list[str] | None = None  # obligatoire et non vide pour Agence et Interco


class DimensionValuePatch(BaseModel):
    """Seuls name, is_active et attributes sont modifiables ; tout autre champ envoyé
    (conservé dans `model_extra`) est refusé en REF-INVALID."""

    model_config = ConfigDict(extra="allow")

    name: str | None = None
    is_active: bool | None = None
    attributes: dict | None = None


class DimensionValueOut(BaseModel):
    dimension: str
    value: str
    name: str
    is_active: bool
    is_header: bool
    is_default: bool
    derived_value: str | None
    attributes: dict
    legal_entities: list[str]  # liste vide = toutes les entités


class LegalEntitiesPut(BaseModel):
    legal_entities: list[str]


class DimensionRuleOut(BaseModel):
    chart_of_accounts: str
    account_number: str
    dimension: str
    rule: str
    value: str | None
    default_value: str | None
    is_editable: bool


class DimensionRulePatch(BaseModel):
    """default_value (code, ou null pour retirer) et is_editable ; tout autre champ (dont
    `rule`) est conservé dans `model_extra` et refusé en REF-INVALID."""

    model_config = ConfigDict(extra="allow")

    default_value: str | None = None
    is_editable: bool | None = None


class DimensionCombinationIn(BaseModel):
    account: str
    dimensions: dict[str, str | None] = {}


class CombinationValueOut(BaseModel):
    dimension: str
    value: str | None
    source: str | None  # ENTERED, DEFAULT, FIXED, DERIVED ; absent à la relecture


class DimensionCombinationOut(BaseModel):
    display_value: str
    account: str
    dimensions: list[CombinationValueOut]
