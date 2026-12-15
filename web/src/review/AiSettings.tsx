import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { useAiSettings, useAiSettingsMutation } from "../api/queries";
import { Loading, Notice, Segmented, SelectField } from "../ui";
import { ui } from "../ui/helpers";
import type { AiMode } from "./ai";
import s from "./ai.module.css";

type State = Schemas["AiSettingsState"];

/** The AI mode and model (stateless). Changing them is free; only the generate buttons cost money. */
export function AiSettingsView({
  state,
  saving,
  error,
  onChange,
}: {
  state: State;
  saving: boolean;
  error?: string | null;
  onChange: (body: Schemas["AiSettingsBody"]) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className={s.ai}>
      <div className={s.settings}>
        <div>
          <p className={ui.muted}>{t("aiReview.mode")}</p>
          <Segmented<AiMode>
            label={t("aiReview.mode")}
            options={state.modes.map((m) => ({ id: m, text: t(`aiReview.modes.${m}`) }))}
            value={state.mode}
            onChange={(mode) => !saving && onChange({ mode, model: state.model })}
          />
        </div>
        <SelectField label={t("aiReview.model")} value={state.model} onChange={(model) => onChange({ mode: state.mode, model: model as State["model"] })} width={220}>
          {state.models.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </SelectField>
      </div>
      <p className={ui.caption}>{t(`aiReview.modeHelp.${state.mode}`)}</p>
      {!state.available && state.mode !== "off" && (
        <Notice tone="warning">
          <p>{t("aiReview.noKey")}</p>
        </Notice>
      )}
      {error && (
        <Notice tone="error" role="alert">
          <p>{t("aiReview.saveError", { message: error })}</p>
        </Notice>
      )}
    </div>
  );
}

export function AiSettings() {
  const { t } = useTranslation();
  const q = useAiSettings();
  const save = useAiSettingsMutation();
  if (q.isPending) return <Loading rows={1} />;
  if (q.isError) return <p role="alert">{t("common.error", { message: q.error.message })}</p>;
  return <AiSettingsView state={q.data} saving={save.isPending} error={save.error?.message} onChange={(body) => save.mutate(body)} />;
}
