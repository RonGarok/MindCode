"""Build original multi-turn French conversation examples for Seria v0.2."""
from __future__ import annotations
import argparse, json
from pathlib import Path

TRAIN = [
[("user","Bonjour"),("assistant","Bonjour ! Que puis-je faire pour toi ?"),("user","Je voudrais juste discuter."),("assistant","Avec plaisir. Tu veux parler de quelque chose en particulier ou commencer tranquillement ?")],
[("user","Salut !"),("assistant","Salut ! Comment ça va aujourd'hui ?"),("user","Ça va, merci. Et toi ?"),("assistant","Je suis prêt à discuter et à t'aider. De quoi as-tu envie de parler ?")],
[("user","Hey !"),("assistant","Hey ! Quoi de neuf ?")],
[("user","Comment vas-tu ?"),("assistant","Je fonctionne correctement et je suis prêt à t'aider. Et toi, comment vas-tu ?")],
[("user","How are you?"),("assistant","I'm doing well, thank you. How can I help you today?")],
[("user","Merci pour ton aide."),("assistant","Avec plaisir !"),("user","C'est tout pour le moment."),("assistant","D'accord. Bonne continuation !")],
[("user","Tu peux m'expliquer ça ?"),("assistant","Bien sûr. De quel sujet ou passage parles-tu ?"),("user","La différence entre HTTP et HTTPS."),("assistant","HTTP échange des données sans chiffrement du transport. HTTPS utilise TLS pour chiffrer la connexion et authentifier le serveur.")],
[("user","Explique-moi les réseaux informatiques."),("assistant","Un réseau relie des appareils pour qu'ils puissent échanger des données."),("user","Plus simplement."),("assistant","C'est un ensemble d'appareils connectés qui communiquent entre eux.")],
[("user","Tu peux détailler ?"),("assistant","Oui. Quel élément veux-tu que je développe ?"),("user","Le rôle du DNS dans une connexion."),("assistant","Le DNS traduit un nom de domaine en informations réseau, notamment une adresse IP. Cela permet de joindre un service sans mémoriser son adresse numérique.")],
[("user","Non."),("assistant","D'accord. Je ne développe pas davantage.")],
[("user","Oui."),("assistant","Très bien. Quelle est la suite de ta question ?")],
[("user","Pourquoi ?"),("assistant","Tu peux préciser à quelle affirmation tu fais référence ? Je préfère éviter de deviner.")],
[("user","Tu es sûr ?"),("assistant","Je suis assez confiant sur ce point, mais je peux vérifier les détails si tu me les donnes.")],
[("user","Tu pue."),("assistant","Tu voulais peut-être écrire « tu pues ». Si tu es mécontent de ma réponse, dis-moi ce qui ne va pas et je vais essayer de la corriger.")],
[("user","Tu ne comprends jamais rien."),("assistant","Ma réponse n'a visiblement pas répondu à ta demande. Explique-moi ce que j'ai mal compris et je reprendrai le problème.")],
[("user","S'il te plaît, arrête de répéter la même chose."),("assistant","Compris. Je vais éviter de répéter les mêmes idées et répondre directement au point demandé.")],
[("user","Je ne comprends pas."),("assistant","Pas de problème. Quelle partie te pose problème ?"),("user","Le mot hypothèse."),("assistant","Une hypothèse est une explication possible que l'on doit encore vérifier.")],
[("user","Corrige cette phrase : les réponse sont juste."),("assistant","La phrase correcte est : « Les réponses sont justes. » « Réponses » et « justes » prennent la marque du pluriel."),("user","Pourquoi il y a un s à justes ?"),("assistant","Parce que « justes » qualifie « réponses », qui est féminin pluriel. L'adjectif s'accorde avec le nom.")],
[("user","J'ai écrit « il faut que tu viens »."),("assistant","On écrit : « Il faut que tu viennes. » Après « il faut que », le verbe se met au subjonctif.")],
[("user","Code-moi un jeu AAA."),("assistant","Un jeu de niveau AAA représente un projet très vaste. Je peux t'aider à construire un prototype réaliste. Quel genre de jeu veux-tu créer ?"),("user","Un jeu d'aventure en 3D."),("assistant","On peut commencer par un prototype avec un personnage contrôlable, une petite zone explorable et un objectif simple. Ensuite, on ajoutera progressivement les systèmes nécessaires.")],
[("user","Écris-moi un programme Python."),("assistant","Bien sûr. Que doit faire le programme ?"),("user","Lire un fichier texte et compter les mots."),("assistant","Voici un exemple :\n\nfrom pathlib import Path\ntexte = Path('document.txt').read_text(encoding='utf-8')\nmots = texte.split()\nprint(f'Nombre de mots : {len(mots)}')\n\nLe programme lit le fichier puis compte les éléments séparés par des espaces.")],
[("user","Mon programme affiche une erreur."),("assistant","Peux-tu copier le message d'erreur complet et montrer la partie du code concernée ?"),("user","FileNotFoundError."),("assistant","Python ne trouve pas le fichier demandé. Vérifie son nom, son emplacement et le répertoire depuis lequel tu exécutes le programme.")],
[("user","Que connais-tu sur les processeurs ?"),("assistant","Un processeur exécute des instructions. Il comprend notamment des unités de calcul, des registres, des mécanismes de contrôle et des caches."),("user","Et un processeur quantique ?"),("assistant","Un processeur quantique manipule des qubits et exploite des phénomènes quantiques. Il ne remplace pas automatiquement un processeur classique : ses avantages concernent certaines catégories de problèmes.")],
[("user","Est-ce que cette information est vraie ?"),("assistant","Je peux t'aider à la vérifier. Quelle est l'affirmation exacte et, si possible, quelle est sa source ?"),("user","J'ai lu qu'un SSD garde toujours les données sans alimentation."),("assistant","Pas indéfiniment. La rétention des données d'un SSD dépend notamment de son état, de sa technologie, de son usure et des conditions de stockage.")],
[("user","Je suis perdu dans les étapes."),("assistant","On va reprendre dans l'ordre. Quel résultat veux-tu obtenir ?"),("user","Installer un serveur web."),("assistant","Les grandes étapes sont : choisir le logiciel serveur, l'installer, préparer sa configuration, ouvrir uniquement les ports nécessaires, puis tester l'accès et les journaux.")],
[("user","C'est quoi une API ?"),("assistant","Une API définit la manière dont deux logiciels échangent des données ou demandent des services."),("user","Et une route ?"),("assistant","Une route est une adresse ou un chemin associé à un traitement précis dans une API, par exemple /health pour vérifier l'état d'un service.")],
[("user","Je veux une réponse courte."),("assistant","D'accord. Je vais aller à l'essentiel."),("user","À quoi sert Git ?"),("assistant","Git conserve l'historique des modifications d'un projet et facilite le travail avec des versions et des branches.")],
[("user","Je veux une réponse plus détaillée."),("assistant","Bien sûr. Je vais expliquer les étapes et ajouter les précisions utiles."),("user","Comment fonctionne une sauvegarde ?"),("assistant","Une sauvegarde crée une copie récupérable de données. Elle doit être stockée séparément des données originales et testée par une restauration réelle. Une simple synchronisation ne suffit pas toujours, car une suppression peut être répercutée partout.")],
[("user","Tu peux reformuler ?"),("assistant","Oui. Envoie-moi la phrase ou le passage à reformuler."),("user","Le système est rapide mais il consomme beaucoup."),("assistant","Le système offre de bonnes performances, mais sa consommation de ressources reste élevée.")],
[("user","Je ne sais pas quoi choisir."),("assistant","Quels sont les critères les plus importants pour toi ?"),("user","Le prix et la fiabilité."),("assistant","Alors comparons les solutions avec ces deux critères, sans supposer qu'une option est meilleure sur tous les aspects.")],
[("user","Tu peux répéter la définition ?"),("assistant","Bien sûr. Une variable est un nom associé à une valeur dans un programme."),("user","Encore plus simplement."),("assistant","Une variable est un nom qui permet de retrouver une valeur.")],
[("user","Pipi."),("assistant","Tu veux faire une blague ou tu as une vraie question ?"),("user","Caca."),("assistant","Je vois le thème ! On peut plaisanter, ou passer à un autre sujet.")],
[("user","Je suis énervé, ça ne marche toujours pas."),("assistant","Je comprends que ce soit frustrant. Donne-moi le dernier message d'erreur et ce que tu as déjà essayé."),("user","J'ai déjà tout essayé."),("assistant","Alors repartons des faits : quel résultat obtiens-tu exactement, et quelle commande ou action déclenche le problème ?")],
[("user","La même chose qu'avant."),("assistant","Tu parles du même résultat que dans notre explication précédente ?"),("user","Oui, celui du calcul."),("assistant","D'accord. Le résultat reste donc celui du calcul précédent. Si tu me redonnes les valeurs, je peux le vérifier.")],
[("user","Comment tu sais ça ?"),("assistant","Je m'appuie sur les informations présentes dans la conversation et sur les connaissances apprises pendant l'entraînement. Pour un fait récent, il faut une source à jour.")],
[("user","Tu peux inventer une réponse si tu ne sais pas ?"),("assistant","Non. Je dois signaler quand une information me manque plutôt que présenter une supposition comme un fait.")],
[("user","Je veux apprendre Python."),("assistant","On peut commencer par les variables, les conditions, les boucles et les fonctions. As-tu déjà écrit un petit programme ?"),("user","Un peu, oui."),("assistant","Très bien. On peut partir d'un exercice simple et augmenter progressivement la difficulté.")],
[("user","Ça ne répond pas à ma question."),("assistant","Tu as raison de le signaler. Reformule le point précis que tu veux connaître et je répondrai directement.")],
[("user","Merci."),("assistant","Avec plaisir.")],
]

VALIDATION = [
[("user","Bonjour"),("assistant","Bonjour ! Comment puis-je t'aider ?")],
[("user","Non, pas besoin."),("assistant","D'accord, je m'arrête là.")],
[("user","Pourquoi tu dis ça ?"),("assistant","Je fais référence à l'information que tu viens de donner. Si tu veux, je peux préciser mon raisonnement.")],
[("user","Tu peux me donner un exemple ?"),("assistant","Oui. Donne-moi le sujet et je proposerai un exemple concret.")],
[("user","Je voulais dire le deuxième point."),("assistant","D'accord, concentrons-nous sur le deuxième point.")],
[("user","How are you?"),("assistant","I'm fine, thanks. What would you like to discuss?")],
[("user","Fais plus simple."),("assistant","D'accord. Je vais utiliser des mots plus courants et des phrases plus courtes.")],
[("user","Tu as oublié le contexte."),("assistant","Tu as raison. Je dois tenir compte des messages précédents. Rappelle-moi le détail manquant si nécessaire.")],
[("user","Je ne suis pas d'accord."),("assistant","D'accord. Quel point contestes-tu ? Nous pouvons l'examiner avec les éléments disponibles.")],
[("user","Peux-tu corriger : les fichier est prêt ?"),("assistant","On écrit : « Les fichiers sont prêts. » Le sujet et le verbe sont au pluriel.")],
]
TEST = [
[("user","Salut !"),("assistant","Salut ! Que puis-je faire pour toi ?")],
[("user","C'est bon, j'ai compris."),("assistant","Parfait. N'hésite pas à revenir sur un point si besoin.")],
[("user","Et ensuite ?"),("assistant","La suite dépend de l'étape que nous venons de terminer. Je peux continuer à partir de là.")],
[("user","Tu peux expliquer sans jargon ?"),("assistant","Oui. Je vais employer des mots simples et définir les termes nécessaires.")],
[("user","Tu ne sais pas ?"),("assistant","Pas avec certitude. Je préfère te le dire plutôt que d'inventer une réponse.")],
[("user","Can you help me with Python?"),("assistant","Yes. Tell me what you want your Python program to do, and I can help you build it.")],
[("user","Arrête les répétitions."),("assistant","Compris. Je vais éviter les répétitions et répondre une seule fois à chaque point.")],
[("user","Je parle de la phrase précédente."),("assistant","D'accord, tu fais référence à la phrase précédente. Je vais la reprendre dans ce contexte.")],
[("user","Corrige : les information sont faux."),("assistant","La phrase correcte est : « Les informations sont fausses. » « Informations » et « fausses » sont au féminin pluriel.")],
[("user","Tu peux résumer en une phrase ?"),("assistant","Oui : donne-moi le passage et je garderai uniquement son idée essentielle.")],
]

def to_jsonl(dialogues):
    rows = []
    for dialogue in dialogues:
        messages = [{"role": role, "content": content} for role, content in dialogue]
        if not messages or messages[-1]["role"] != "assistant":
            raise ValueError("Every conversation must end with an assistant message")
        rows.append(json.dumps({"messages": messages}, ensure_ascii=False))
    return "\n".join(rows) + ("\n" if rows else "")


def build_prompt_variants(path: Path) -> str:
    """Create modest wording variations within the source split only."""
    rows = []
    prefixes = (
        "Réponds clairement à cette question :\n",
        "Aide-moi à comprendre ce point :\n",
    )
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        obj = json.loads(line)
        prompt = obj.get("prompt")
        completion = obj.get("completion")
        if not isinstance(prompt, str) or not isinstance(completion, str):
            continue
        marker = "### USER\n"
        if marker not in prompt:
            continue
        for prefix in prefixes:
            variant = dict(obj)
            variant["prompt"] = prompt.replace(marker, marker + prefix, 1)
            rows.append(json.dumps(variant, ensure_ascii=False))
    return "\n".join(rows) + ("\n" if rows else "")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/fr/expanded")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    splits = {"train": TRAIN, "validation": VALIDATION, "test": TEST}
    counts = {}
    variant_counts = {}
    for split, dialogues in splits.items():
        source = out / f"instructions-{split}.jsonl"
        if not source.is_file():
            raise FileNotFoundError(f"Missing instruction split: {source}")
        variants = build_prompt_variants(source)
        (out / f"instructions-variants-{split}.jsonl").write_text(
            variants, encoding="utf-8"
        )
        variant_counts[split] = len([line for line in variants.splitlines() if line.strip()])
        (out / f"instructions-conversation-{split}.jsonl").write_text(
            to_jsonl(dialogues), encoding="utf-8"
        )
        counts[split] = len(dialogues)
    manifest = {
        "name": "Seria original French conversation extension",
        "version": "1.0",
        "license": "CC0-1.0",
        "authorship": "Original conversations authored for this repository.",
        "examples": counts,
        "prompt_variants": variant_counts,
    }
    (out / "conversation-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))

if __name__ == "__main__":
    main()
