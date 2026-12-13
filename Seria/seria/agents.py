from dataclasses import dataclass
from .skills import load_skills

@dataclass
class AgentPlan:
    agent: str
    instruction: str

def route_agent(prompt: str) -> AgentPlan:
    text = prompt.lower()
    if any(x in text for x in ("skill", "compétence", "crée une règle", "nouvelle règle")):
        return AgentPlan("skill", "Conçois une fiche Skill concise avec son objectif, ses règles, ses exemples et ses limites. Ne prétends pas l'avoir enregistrée automatiquement.")
    if any(x in text for x in ("traceback", "exception", "bug", "erreur", "ne fonctionne pas")):
        return AgentPlan("debug", "Diagnostique prudemment le problème, distingue les faits des hypothèses et propose un correctif vérifiable.")
    if any(x in text for x in ("readme", "documentation", "documente", "explique")):
        return AgentPlan("documentation", "Produis une explication structurée, exacte et adaptée au niveau demandé.")
    if any(x in text for x in ("code", "fonction", "classe", "script", "programme", "développe")):
        return AgentPlan("code", "Conçois une solution maintenable. Vérifie les entrées, les erreurs et les cas limites.")
    return AgentPlan("general", "Réponds directement, clairement et sans inventer de faits.")

def build_prompt(user_prompt: str, max_skills: int = 4, max_context_chars: int = 12000) -> tuple[str, str]:
    plan = route_agent(user_prompt)
    skills = load_skills(user_prompt, max_skills, max_context_chars)
    prompt = (
        "### SYSTEM\nTu es Seria, le modèle de programmation de MindCode. "
        "Sois précis. Si tu ne sais pas, dis-le. N'affirme pas avoir exécuté du code sans l'avoir fait.\n"
        f"### AGENT\n{plan.agent}: {plan.instruction}\n"
        f"### SKILLS\n{skills}\n"
        f"### USER\n{user_prompt}\n### ASSISTANT\n"
    )
    return prompt, plan.agent
