// Libellés d'affichage des règles d'axes renvoyées par l'API (aucune règle de gestion ici).
const LABELS: Record<string, string> = {
  REQUIRED: "Obligatoire",
  OPTIONAL: "Facultative",
  FORBIDDEN: "Interdite",
  FIXED: "Valeur imposée",
  DERIVED: "Dérivée",
  DERIVED_FROM_TYPE_MISSION: "Dérivée du type de mission",
};

const ABBREVIATIONS: Record<string, string> = {
  REQUIRED: "O",
  OPTIONAL: "F",
  FORBIDDEN: "–",
  FIXED: "VI",
  DERIVED: "D",
  DERIVED_FROM_TYPE_MISSION: "DT",
};

export const ruleLabel = (rule: string) => LABELS[rule] ?? rule;
export const ruleAbbreviation = (rule: string) => ABBREVIATIONS[rule] ?? rule;
export const RULE_CODES = Object.keys(LABELS);
