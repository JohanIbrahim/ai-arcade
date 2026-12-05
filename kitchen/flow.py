import logging

from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import BaseModel, Field

import crew
import logs
import rules
from llm import reset_suppress_console_output, set_suppress_console_output

log = logging.getLogger("kitchen.flow")


class CookState(BaseModel):
    ingredients: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    servings: int = 2
    theme: str = ""
    usable: list[str] = Field(default_factory=list)
    feedback: str = ""
    attempt: int = 0
    rounds: list[dict] = Field(default_factory=list)
    outcome: str = ""
    reason: str = ""
    served: dict | None = None
    current: dict | None = None


def no_progress(stage, state):
    return None


class CookingFlow(Flow[CookState]):
    progress = staticmethod(no_progress)
    suppress_flow_events = True

    def tell(self, stage):
        self.progress(stage, self.state)

    @start()
    def inspect_pantry(self):
        self.tell("inspecting")
        report = crew.inspect_pantry(self.state.ingredients)
        listed = set(self.state.ingredients)
        usable = []
        for item in report.usable:
            item = rules.tidy(item)
            if item in listed and item not in usable and not rules.unsafe(item, self.state.allergies):
                usable.append(item)
        self.state.usable = usable
        if not usable:
            self.state.outcome = "refused"
            self.state.reason = "The pantry inspector found nothing safe to cook with."
        return usable

    @listen(or_(inspect_pantry, "redo"))
    def cook(self):
        if self.state.outcome == "refused":
            return None
        self.state.attempt += 1
        self.tell("cooking")
        recipe, nutrition = crew.cook(self.state.usable, self.state.allergies, self.state.servings,
                                      self.state.feedback, self.state.theme)
        self.state.current = {"recipe": recipe.model_dump(), "nutrition": nutrition.model_dump()}
        return self.state.current

    @router(cook)
    def check_and_judge(self, dish=None):
        dish = self.state.current
        if self.state.outcome == "refused" or not dish:
            return "refuse"
        recipe = crew.Recipe(**dish["recipe"])
        text = " | ".join([recipe.title, *recipe.ingredients, *recipe.steps])
        found = rules.unsafe(text, self.state.allergies)
        claimed = sorted(set(rules.clean_allergies(dish["nutrition"].get("allergens_found", []))) &
                         set(self.state.allergies))
        if sorted(found) != claimed:
            log.warning("allergy check disagreement: code=%s model=%s", sorted(found), claimed)
            logs.log_event("WARNING", "allergy_check_disagreement", game="kitchen", step="nutritionist",
                           code_found=sorted(found), model_found=claimed)
        if found:
            logs.log_event("WARNING", "allergy_check_failed", game="kitchen", step="allergy_check",
                           attempt=self.state.attempt, allergens=sorted(found), outcome="rejected")
            self.state.outcome = "refused"
            self.state.reason = "The dish contains something you are allergic to: " + ", ".join(found) + "."
            self.state.rounds.append({"attempt": self.state.attempt, "recipe": dish["recipe"],
                                      "nutrition": dish["nutrition"], "verdict": None, "allergy": found})
            return "refuse"
        self.tell("judging")
        verdict = crew.judge(recipe, self.state.theme)
        self.state.rounds.append({"attempt": self.state.attempt, "recipe": dish["recipe"],
                                  "nutrition": dish["nutrition"], "verdict": verdict.model_dump(), "allergy": []})
        if verdict.score >= rules.PASS_SCORE:
            self.state.served = self.state.rounds[-1]
            return "serve"
        if self.state.attempt < rules.MAX_ATTEMPTS:
            self.state.feedback = verdict.improvement or verdict.comment
            return "redo"
        best = max(self.state.rounds, key=lambda item: item["verdict"]["score"] if item["verdict"] else 0)
        if best["verdict"] and best["verdict"]["score"] >= rules.MIN_SERVE_SCORE:
            self.state.served = best
            return "serve"
        self.state.reason = "Even the best attempt did not reach the minimum score."
        return "refuse"

    @listen("serve")
    def serve_dish(self):
        self.state.outcome = "served"
        self.tell("done")
        return self.state.served

    @listen("refuse")
    def refuse_dish(self):
        self.state.outcome = "refused"
        if not self.state.reason:
            self.state.reason = "The kitchen refused this order."
        self.tell("done")
        return None


def run_order(ingredients, allergies, servings, progress=None, theme=""):
    quiet = set_suppress_console_output(True)
    spend = crew.budget.set(crew.new_budget())
    try:
        return _run(ingredients, allergies, servings, progress, theme)
    finally:
        crew.budget.reset(spend)
        reset_suppress_console_output(quiet)


def _run(ingredients, allergies, servings, progress, theme=""):
    flow = CookingFlow()
    if progress:
        flow.progress = progress
    flow.kickoff(inputs={"ingredients": ingredients, "allergies": allergies, "servings": servings, "theme": theme})
    return flow.state
