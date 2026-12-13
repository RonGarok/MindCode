from dataclasses import dataclass
from .skills import load_skills


@dataclass
class AgentPlan:
    agent: str
    instruction: str


def route_agent(prompt: str) -> AgentPlan:
    text = prompt.lower()
    if any(x in text for x in ("skill", "compétence", "crée une règle", "nouvelle règle")):
        return AgentPlan("skill", "Conçois une fiche Skill concise avec son objectif, ses règles, ses exemples et ses limites.")
    if any(x in text for x in ("traceback", "exception", "bug", "erreur", "ne fonctionne pas")):
        return AgentPlan("debug", "Diagnostique prudemment le problème, distingue les faits des hypothèses et propose un correctif vérifiable.")
    if any(x in text for x in ("readme", "documentation", "documente", "explique")):
        return AgentPlan("documentation", "Produis une explication structurée, exacte et adaptée au niveau demandé.")
    if any(x in text for x in ("code", "fonction", "classe", "script", "programme", "développe")):
        return AgentPlan("code", "Conçois une solution maintenable. Vérifie les entrées, les erreurs et les cas limites.")
    return AgentPlan("general", "Réponds directement, clairement et sans inventer de faits.")


def build_prompt(user_prompt: str, max_skills: int = 0, max_context_chars: int = 12000) -> tuple[str, str]:
    """Keep inference prompt compact and structurally aligned with chat training data.

    Skills remain available to the orchestrator, but injecting long Markdown files into
    a tiny byte-level context pushed the actual user request/system prefix out of view.
    """
    plan = route_agent(user_prompt)
    system = (
        "Tu es Seria, le modèle de langage de MindCode. "
        "Réponds en français sauf demande contraire. Sois précis et concis. "
        "Si tu ne sais pas, dis-le. N'affirme pas avoir exécuté du code sans l'avoir fait.\n"
        f"Consigne de tâche : {plan.instruction}"
    )
    prompt = f"### SYSTEM\n{system}\n### USER\n{user_prompt.strip()}\n### ASSISTANT\n"
    return prompt, plan.agent
