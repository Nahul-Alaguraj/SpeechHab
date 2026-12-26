// One printable page for a therapist or the family. Reads results only: it never starts a paid call.
import { button, getJSON, h } from "./core.js";
import { compareList, dailyChart, patternCard } from "./results.js";

const page = document.getElementById("report");
const params = new URLSearchParams(location.search);
const who = new URLSearchParams({ user: params.get("user") || "", lang: params.get("lang") || "hi-IN" });

async function load() {
  const [cfg, profile, progress] = await Promise.all(["/api/config", "/api/profile?" + who, "/api/progress?" + who].map((u) => getJSON(u)));
  const language = cfg.languages.find((l) => l.code === who.get("lang")).label;
  const patterns = profile.patterns.filter((p) => p.n);
  page.replaceChildren(...[
    h("header.bar", {}, h("span.brand", {}, h("img", { src: "/icon.svg", alt: "", width: 36, height: 36 }), "SpeechHab"),
      h("span.no-print", {}, button("primary", "text", "Save or print", () => print()))),
    progress.sample && h("p.banner", {}, "Demo data: these results are made up."),
    h("h1", {}, `${language} practice report`),
    h("p.lead", {}, `${new Date().toLocaleDateString("en-IN", { dateStyle: "long" })}. ${progress.attempts} words tried on ${progress.daily.length} days.`),
    h("section.block", {}, h("h2", {}, "Then and now"), h("div.two", {}, progress.compare.length ? compareList(progress.compare)
      : h("p.empty", {}, "Not enough tries yet to compare the first check-in with now."))),
    h("section.block", {}, h("h2", {}, "Sounds by pattern"), h("div.two", {}, patterns.length ? patterns.slice(0, 4).map(patternCard) : h("p.empty", {}, "No results yet."))),
    h("section.block", {}, h("h2", {}, "Clear sounds by day"), dailyChart(progress.daily)),
    progress.summary && h("section.block", {}, h("h2", {}, "Notes for the family"), h("p", { style: "white-space:pre-wrap" }, progress.summary)),
    h("section.block", {}, h("p.small", {}, "This report comes from home practice with an automatic speech recogniser. It is not a diagnosis and has not been clinically validated. "
      + "The app compares what the recogniser wrote with the target word, so it can miss errors and can flag correct speech. Percentages from few tries are rough.")),
  ].filter(Boolean));
}
load().catch((e) => page.replaceChildren(h("h1", {}, "We could not open this report"), h("p.lead", {}, e.message)));
