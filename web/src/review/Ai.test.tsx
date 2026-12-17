import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import type { ReactNode } from "react";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../api/client";
import { keys } from "../api/queries";
import { makeFormat } from "../i18n/format";
import { resources } from "../i18n/resources";
import { aiView, allows, hindsightLine, paidStep, usd } from "./ai";
import { AiGameReviewView } from "./AiGameReview";
import { PaidActionView } from "./AiParts";
import { AiSettingsView } from "./AiSettings";
import { AiSummaryView } from "./AiSummary";
import { ExplainRoundView } from "./ExplainRound";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const EVIL = "<img src=x onerror=alert(1)>";
const noop = () => {};
const estimate: Schemas["AiEstimate"] = { input_tokens: 6088, output_tokens: 3000, usd: 0.0428, method: "chars" };
const meta = {
  passed: true, problems: [], model: "claude-sonnet-5-5", fallback_models: [], attempts: 1, input_tokens: 6200,
  output_tokens: 2100, created_at: "2026-12-15T07:49:11+00:00", stale: false, lang: "en", via: "direct" as const,
};
const summaryResult: Schemas["AiSummaryResult"] = {
  ...meta,
  result: {
    verdict: `You lost the key rounds. ${EVIL}`,
    points: [
      { kind: "fix", title: "Slow first shots", detail: "812 ms in round 13.", rounds: [18, 13] },
      { kind: "keep", title: "Opening kills", detail: "6/7 opening duels won.", rounds: [] },
      { kind: "fix", title: "Unused utility", detail: "0.88 grenades left per death.", rounds: [4] },
    ],
    drills: [{ name: "Counter-strafe map", how: "15 minutes before playing.", for_point: 1 }],
    rewatch: [{ round: 13, tick: 83909, look_for: `Your crosshair on the peek. ${EVIL}` }],
    hindsight: ["2 enemies had you in a crossfire (hindsight)."],
  },
};
const settings: Schemas["AiSettingsState"] = {
  mode: "off", model: "claude-sonnet-5-5", modes: ["off", "match_summary", "round_on_demand"],
  models: ["claude-sonnet-5-5", "claude-haiku-5-5"], available: true,
};
const summaryState = (over: Partial<Schemas["AiSummaryState"]> = {}): Schemas["AiSummaryState"] => ({
  mode: "match_summary", allowed: true, available: true, model: "claude-sonnet-5-5", estimate, result: null, ...over,
});
const roundState = (over: Partial<Schemas["AiRoundState"]> = {}): Schemas["AiRoundState"] => ({
  mode: "round_on_demand", allowed: true, available: true, model: "claude-haiku-5-5", estimate: { ...estimate, usd: 0.001 },
  round: 13, result: null, ...over,
});

function withQueries(node: ReactNode, mode: Schemas["AiSettingsState"]["mode"]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  qc.setQueryData(keys.aiSettings(), { ...settings, mode });
  qc.setQueryData(keys.aiSummary("d1", "en", "jkowi"), summaryState({ mode }));
  return renderToString(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("what the AI parts show", () => {
  it("follows the mode levels and the API state", () => {
    expect(allows("off", "match_summary")).toBe(false);
    expect(allows("match_summary", "round_on_demand")).toBe(false);
    expect(allows("round_on_demand", "match_summary")).toBe(true);
    expect(aiView("off", "match_summary", { available: true, result: {} })).toBe("off");
    expect(aiView("match_summary", "round_on_demand", null)).toBe("locked");
    expect(aiView("match_summary", "match_summary", { available: false, result: {} })).toBe("result");
    expect(aiView("match_summary", "match_summary", { available: false, result: null })).toBe("noKey");
    expect(aiView("round_on_demand", "round_on_demand", { available: true, result: null })).toBe("offer");
  });

  it("drops the (hindsight) tag from a hindsight line, keeping the full stop", () => {
    expect(hindsightLine("3 musuh tidak ada di radarmu (hindsight).")).toBe("3 musuh tidak ada di radarmu.");
    expect(hindsightLine("2 enemies had you in sight (Hindsight)")).toBe("2 enemies had you in sight");
    expect(hindsightLine("A (hindsight) word mid-line stays.")).toBe("A (hindsight) word mid-line stays.");
  });

  it("formats the estimated cost per language", () => {
    expect(usd(0.0428, makeFormat("en"))).toBe("$0.043");
    expect(usd(0.0428, makeFormat("id"))).toBe("$0,043");
    expect(usd(0.0021, makeFormat("en"))).toBe("$0.0021");
  });
});

describe("paid confirmation flow", () => {
  it("runs the paid call only from the confirmation step", () => {
    let s = paidStep("idle", "confirm");
    expect(s).toEqual({ step: "idle", run: false });
    s = paidStep("idle", "ask");
    expect(s).toEqual({ step: "asking", run: false });
    expect(paidStep(s.step, "cancel")).toEqual({ step: "idle", run: false });
    expect(paidStep(s.step, "confirm")).toEqual({ step: "idle", run: true });
  });

  it("shows the button with the cost, then a confirmation that repeats model and cost", () => {
    const props = { label: "Generate summary (~$0.043)", confirmText: "This costs about $0.043. Generate?", pending: false, onAsk: noop, onConfirm: noop, onCancel: noop };
    const idle = renderToString(<PaidActionView {...props} asking={false} />);
    expect(idle).toContain("Generate summary (~$0.043)");
    expect(idle).not.toContain("Yes, generate (paid)");
    const asking = renderToString(<PaidActionView {...props} asking />);
    expect(asking).toContain("This costs about $0.043. Generate?");
    expect(asking).toContain("Yes, generate (paid)");
    expect(asking).toContain("Cancel");
  });
});

describe("AI settings", () => {
  it("shows the three modes with off selected by default, and the model", () => {
    const html = renderToString(<AiSettingsView state={settings} saving={false} onChange={noop} />);
    expect(html).toContain("Off ($0)");
    expect(html).toContain("Match review");
    expect(html).toContain("Review + explain rounds");
    expect(html).toMatch(/aria-checked="true"[^>]*>Off \(\$0\)/);
    expect(html).toContain("claude-haiku-5-5");
    expect(html).toContain("no AI, no cost");
  });

  it("warns about a missing key only when the AI is on", () => {
    const off = renderToString(<AiSettingsView state={{ ...settings, available: false }} saving={false} onChange={noop} />);
    expect(off).not.toContain("LLM_API_KEY");
    const on = renderToString(<AiSettingsView state={{ ...settings, mode: "match_summary", available: false }} saving={false} onChange={noop} />);
    expect(on).toContain("LLM_API_KEY");
  });
});

describe("AI on the Review match page", () => {
  it("with the AI off shows only the hint (and folded settings), no paid button", () => {
    const html = withQueries(<AiGameReviewView mode="off" demoId="d1" player="jkowi" rounds={[1, 2]} />, "off");
    expect(html).toContain("It is off by default ($0)");
    expect(html).toContain("AI settings");
    expect(html).not.toContain("Generate review");
    expect(html).not.toContain("Explain this round");
  });

  it("with match_summary offers the summary and keeps round explanations locked", () => {
    const html = withQueries(<AiGameReviewView mode="match_summary" demoId="d1" player="jkowi" rounds={[1, 2]} />, "match_summary");
    expect(html).toContain("Generate review (~$0.043)");
    expect(html).toContain("Round explanations are off");
    expect(html).not.toContain("Explain this round");
  });
});

describe("AI match summary", () => {
  it("offers a new summary with its estimated cost", () => {
    const html = renderToString(<AiSummaryView mode="match_summary" state={summaryState()} pending={false} generate={noop} />);
    expect(html).toContain("Generate review (~$0.043)");
    expect(html).toContain("no other players&#x27; names");
  });

  it("shows a cached summary without a new call, hindsight apart, model text as text", () => {
    const html = renderToString(
      <MemoryRouter>
        <AiSummaryView mode="match_summary" state={summaryState({ result: summaryResult })} pending={false} generate={noop} replay={(r, t) => `/replay/d1/${r}?t=${t}`} />
      </MemoryRouter>,
    );
    expect(html).not.toContain("Generate review");
    expect(html).toContain("You lost the key rounds.");
    expect(html).toContain("3 points");
    expect(html).toMatch(/>Fix<\/span> <b>Slow first shots<\/b>/);
    expect(html).toMatch(/>Keep<\/span> <b>Opening kills<\/b>/);
    expect(html).toContain("rounds 13, 18"); // sorted
    expect(html).toContain("for point 1");
    expect(html).toContain("Rewatch");
    expect(html).toContain('href="/replay/d1/13?t=83909"'); // the death to rewatch, in the radar replay
    expect(html).toContain("demo_gototick 83909");
    expect(html).toContain("Hindsight");
    expect(html).toContain("2 enemies had you in a crossfire.");
    expect(html).not.toContain("<img");
    expect(html).toContain("Regenerate");
    expect(html).toContain("claude-sonnet-5-5");
  });

  it("shows the failed check and stale warnings", () => {
    const bad = { ...summaryResult, passed: false, stale: true, problems: ["summary: numbers not in the input: 42"] };
    const html = renderToString(<AiSummaryView mode="match_summary" state={summaryState({ result: bad })} pending={false} generate={noop} />);
    expect(html).toContain("failed the number check");
    expect(html).toContain("numbers not in the input: 42");
    expect(html).toContain("older Game Review data");
  });

  it("says when the key is missing instead of offering the call", () => {
    const html = renderToString(<AiSummaryView mode="match_summary" state={summaryState({ available: false })} pending={false} generate={noop} />);
    expect(html).toContain("LLM_API_KEY");
    expect(html).not.toContain("Generate review");
  });
});

describe("Explain this round", () => {
  const explanation: Schemas["AiRoundResult"] = {
    ...meta,
    model: "claude-haiku-5-5",
    result: { summary: "You died early.", moments: [{ idx: 3, explanation: "No clear error." }], takeaway: "Hold with a teammate.", hindsight: [] },
  };

  it("with the AI off is only a hint", () => {
    const html = renderToString(<ExplainRoundView mode="off" round={13} state={undefined} pending={false} generate={noop} />);
    expect(html).toContain("AI round explanations exist");
    expect(html).not.toContain("Explain this round");
  });

  it("is locked under match_summary", () => {
    const html = renderToString(<ExplainRoundView mode="match_summary" round={13} state={undefined} pending={false} generate={noop} />);
    expect(html).toContain("Round explanations are off");
  });

  it("offers one paid call with the cost in round_on_demand", () => {
    const html = renderToString(<ExplainRoundView mode="round_on_demand" round={13} state={roundState()} pending={false} generate={noop} />);
    expect(html).toContain("Explain this round (~$0.0010)");
  });

  it("shows a cached explanation with moments named by time and type", () => {
    const html = renderToString(
      <ExplainRoundView
        mode="round_on_demand"
        round={13}
        state={roundState({ result: explanation })}
        moments={[{ idx: 3, clock_s: 37.2, type: "death" }]}
        pending={false}
        generate={noop}
      />,
    );
    expect(html).not.toContain("Explain this round (");
    expect(html).toContain("0:37 · Death");
    expect(html).toContain("No clear error.");
    expect(html).toContain("Hold with a teammate.");
    expect(html).not.toContain("Hindsight");
  });

  it("shows the request in Indonesian", async () => {
    await i18n.changeLanguage("id");
    try {
      const html = renderToString(<ExplainRoundView mode="round_on_demand" round={13} state={roundState()} pending={false} generate={noop} />);
      expect(html).toContain("Jelaskan ronde ini (~$0,0010)");
    } finally {
      await i18n.changeLanguage("en");
    }
  });
});
