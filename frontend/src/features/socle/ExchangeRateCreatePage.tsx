import { Input } from "@fluentui/react-components";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { foundationApi } from "../../api/foundation";
import { DetailPage, FieldGrid } from "../../components/DetailPage";
import { FormField } from "../../components/FormField";
import { useNotify } from "../../components/notifications";
import { CurrencySelect } from "./CurrencySelect";

const LABELS = {
  from_currency: "Devise de",
  to_currency: "Devise vers",
  rate_type: "Type de taux",
  valid_from: "Valide à partir du",
  rate: "Taux",
};

export function ExchangeRateCreatePage() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const notify = useNotify();
  const [params] = useSearchParams();
  const [draft, setDraft] = useState({
    from_currency: params.get("from") ?? "",
    to_currency: params.get("to") ?? "",
    rate_type: "DEFAULT",
    valid_from: "",
    rate: "",
  });
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));

  const save = useMutation({
    mutationFn: () => foundationApi.createExchangeRate(draft),
    onSuccess: async (saved) => {
      await client.invalidateQueries({ queryKey: ["exchange-rates"] });
      notify.success(`Taux ${saved.from_currency}/${saved.to_currency} créé.`);
      navigate(`/socle/taux-de-change?from=${saved.from_currency}&to=${saved.to_currency}`);
    },
  });

  return (
    <DetailPage
      title="Nouveau taux de change"
      crumb="Nouveau taux"
      mode="create"
      error={save.error}
      onDismissError={() => save.reset()}
      saving={save.isPending}
      onSave={() => save.mutate()}
      onCancel={() => navigate("/socle/taux-de-change")}
      fieldLabels={LABELS}
      sections={[
        {
          key: "general",
          title: "Taux",
          content: (
            <FieldGrid>
              <FormField label={LABELS.from_currency} name="from_currency" error={save.error} required>
                <CurrencySelect value={draft.from_currency} onChange={(v) => set({ from_currency: v })} ariaLabel={LABELS.from_currency} />
              </FormField>
              <FormField label={LABELS.to_currency} name="to_currency" error={save.error} required>
                <CurrencySelect value={draft.to_currency} onChange={(v) => set({ to_currency: v })} ariaLabel={LABELS.to_currency} />
              </FormField>
              <FormField label={LABELS.rate_type} name="rate_type" error={save.error}>
                <Input value={draft.rate_type} onChange={(_, d) => set({ rate_type: d.value })} />
              </FormField>
              <FormField label={LABELS.valid_from} name="valid_from" error={save.error} required>
                <Input type="date" value={draft.valid_from} onChange={(_, d) => set({ valid_from: d.value })} />
              </FormField>
              <FormField label={LABELS.rate} name="rate" error={save.error} required hint="Saisir avec un point décimal (ex. 1.0850).">
                <Input inputMode="decimal" value={draft.rate} onChange={(_, d) => set({ rate: d.value })} />
              </FormField>
            </FieldGrid>
          ),
        },
      ]}
    />
  );
}
