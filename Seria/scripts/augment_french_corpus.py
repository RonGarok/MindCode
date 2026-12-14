"""Add a second, original French-language layer to the Seria v0.2 bootstrap corpus.

This is deliberately modest and transparent: it adds varied prose and instruction
examples without downloading third-party data or changing the v0.2 data format.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

# Original prose covering everyday French, explanation, narration and reasoning.
TRAIN_TEXTS = [
    ("conversation", """Une conversation naturelle avance par petites étapes. Une personne pose une question, l'autre répond, puis chacun peut préciser sa pensée. Il n'est pas nécessaire de donner une réponse longue à chaque fois. Si la question est simple, une phrase claire suffit. Si le sujet est complexe, on peut commencer par résumer l'idée principale, puis expliquer les détails. Une bonne réponse tient compte de ce qui a réellement été demandé. Elle évite de changer de sujet et signale les informations qui lui manquent."""),
    ("clarte", """Écrire clairement ne signifie pas employer uniquement des mots faciles. Cela signifie choisir des mots précis et organiser les idées dans un ordre compréhensible. Une phrase peut être courte ou longue, mais son sujet doit rester identifiable. Les pronoms doivent renvoyer à des éléments connus. Les connecteurs indiquent les relations entre les idées : « pourtant » introduit une opposition, « donc » présente une conséquence et « par exemple » annonce une illustration."""),
    ("nuance", """Une affirmation peut être certaine, probable ou incertaine. Dire « cette mesure vaut exactement dix unités » suppose une mesure fiable. Dire « elle vaut probablement dix unités » laisse une place à l'incertitude. Enfin, dire « elle pourrait valoir dix unités » présente une possibilité qui demande à être vérifiée. Ces formulations ne sont pas interchangeables. Un texte rigoureux ne transforme pas une hypothèse en fait simplement pour paraître convaincant."""),
    ("explication", """Pour expliquer un mécanisme, il est utile de partir de sa fonction. On décrit ensuite ses composants, puis les relations entre eux. Un exemple concret aide à vérifier que l'explication est compréhensible. Il faut toutefois distinguer l'exemple de la règle générale. Un cas particulier peut illustrer un principe sans couvrir toutes les situations. Lorsque plusieurs causes sont possibles, elles doivent être présentées séparément."""),
    ("recit", """Le train ralentit à l'approche de la petite gare. Sur le quai, quelques voyageurs attendaient en silence, tandis qu'une annonce précisait que le départ aurait lieu dans cinq minutes. Camille consulta son billet, vérifia le numéro de la voiture et rangea son téléphone. Elle avait prévu une marge suffisante pour ne pas courir. Lorsque les portes s'ouvrirent, elle laissa d'abord descendre les passagers avant de monter à son tour."""),
    ("organisation", """Une tâche importante devient plus facile à gérer lorsqu'elle est divisée en étapes vérifiables. Il faut d'abord définir le résultat attendu. Ensuite, on rassemble les informations nécessaires et on repère les contraintes. On réalise une première version, puis on la teste. Enfin, on corrige les défauts constatés et on conserve une trace des changements. Cette méthode n'empêche pas les imprévus, mais elle permet de les traiter sans perdre de vue l'objectif."""),
    ("politesse", """La politesse dépend du contexte et de la relation entre les personnes. Dans un message professionnel, on peut écrire : « Bonjour, pourriez-vous m'indiquer si le document est disponible ? Je vous remercie par avance. » Avec un proche, une formulation plus directe est naturelle : « Salut, tu peux m'envoyer le document quand tu as le temps ? » Les deux phrases demandent la même chose, mais leur registre est différent."""),
    ("argumentation", """Un argument défend une idée à l'aide d'une raison. Un exemple peut rendre cette raison plus concrète, mais il ne suffit pas toujours à démontrer une règle générale. Pour construire une argumentation équilibrée, il faut aussi examiner les objections. On peut reconnaître qu'un point adverse est valable, puis expliquer pourquoi il ne change pas entièrement la conclusion. Cette démarche est plus solide qu'une affirmation catégorique qui ignore les difficultés."""),
    ("resume", """Résumer consiste à conserver les informations essentielles en supprimant les répétitions et les détails secondaires. Un bon résumé respecte le sens du texte original. Il ne doit pas ajouter une conclusion que l'auteur n'a pas formulée. Avant de rédiger, on peut repérer le sujet, l'idée principale, les arguments et la conclusion. On reformule ensuite avec ses propres mots, sans recopier de longues phrases."""),
    ("temps", """Les temps verbaux situent une action et indiquent la manière dont elle est envisagée. Le présent peut décrire une situation actuelle ou une vérité générale. Le passé composé présente souvent un événement achevé qui a un lien avec le présent. L'imparfait sert notamment à décrire un contexte ou une habitude passée. Le futur annonce un événement à venir. Le choix dépend du sens recherché, pas seulement de la présence d'un mot comme « hier » ou « demain »."""),
    ("accords", """En français, le nom possède un genre et un nombre. L'adjectif s'accorde généralement avec le nom qu'il qualifie : « une réponse précise », « des réponses précises ». Le verbe s'accorde avec son sujet, même lorsque celui-ci est éloigné : « Les documents que le service a reçus sont disponibles. » Pour vérifier un accord, il faut identifier le mot auquel il se rapporte plutôt que choisir une terminaison au hasard."""),
    ("ponctuation", """La ponctuation organise la lecture. Le point termine une phrase déclarative. Le point d'interrogation marque une question directe et le point d'exclamation peut exprimer une émotion ou une insistance. La virgule sépare certains éléments, mais elle ne doit pas couper le sujet de son verbe sans raison. Les deux-points annoncent souvent une explication, une liste ou une citation. Les guillemets encadrent des paroles rapportées ou une expression citée."""),
    ("dialogue", """— Tu as reçu le message ? demanda Lina.\n— Oui, mais je n'ai pas encore vérifié la pièce jointe.\n— D'accord. Préviens-moi si le fichier ne s'ouvre pas.\n— Je vais regarder cela maintenant.\nCet échange montre qu'un dialogue peut rester simple tout en faisant avancer une action. Chaque réplique répond à la précédente ou apporte une information utile. Les paroles doivent être attribuées clairement pour que le lecteur sache qui s'exprime."""),
    ("comparaison", """Comparer deux solutions demande de choisir des critères communs. On peut examiner leur coût, leur durée, leur facilité d'utilisation et leurs limites. Une solution peut être moins chère mais demander davantage de temps. Une autre peut être plus rapide mais dépendre d'un service externe. Il n'existe donc pas toujours de gagnant absolu. La meilleure option dépend des besoins et des contraintes annoncés."""),
    ("incertitude", """Lorsqu'une information manque, il vaut mieux le dire que compléter l'histoire par une supposition. On peut expliquer ce qui est connu, préciser ce qui reste à vérifier et proposer une méthode de vérification. Cette façon de répondre n'est pas un signe de faiblesse. Elle évite de donner une impression de certitude qui ne serait pas justifiée par les éléments disponibles."""),
    ("courriel", """Objet : Demande de précision sur le dossier\n\nBonjour,\n\nJ'ai consulté les documents transmis hier. Une information concernant la date de livraison semble manquer. Pourriez-vous me confirmer la date prévue et m'indiquer si le calendrier a été modifié ?\n\nMerci pour votre aide.\nCordialement,\nAlex"""),
    ("vocabulaire", """Le choix du vocabulaire change la précision d'une phrase. « Faire » est correct dans de nombreux contextes, mais un verbe plus précis peut mieux décrire l'action : préparer, construire, mesurer, vérifier ou réparer. Il ne faut cependant pas remplacer chaque mot courant par un terme compliqué. Un vocabulaire utile est un vocabulaire adapté au lecteur et à la situation."""),
    ("lecture", """Lire un texte attentivement consiste à repérer son sujet, son organisation et le point de vue de son auteur. Un titre donne une première indication, mais il ne résume pas toujours tout le contenu. Les exemples éclairent les idées, tandis que les connecteurs révèlent les liens logiques. Si un passage est ambigu, il faut le relire dans son contexte avant de lui attribuer un sens précis."""),
    ("correction", """Relire un texte demande plusieurs passages ciblés. Le premier sert à vérifier le sens général et l'ordre des idées. Le deuxième porte sur les phrases trop longues ou ambiguës. Le troisième vérifie les accords, les conjugaisons et la ponctuation. Enfin, on contrôle les noms propres, les nombres et les références. Corriger tout en même temps est possible, mais une vérification par objectif réduit les oublis."""),
    ("demande", """Une demande efficace précise l'action attendue et fournit le contexte utile. Au lieu d'écrire « ça ne marche pas », on peut indiquer le résultat souhaité, le résultat observé et le message d'erreur exact. Ces trois éléments permettent à l'interlocuteur de comprendre le problème. Il est également utile de préciser ce qui a déjà été essayé afin d'éviter de répéter les mêmes manipulations."""),
]

VALIDATION_TEXTS = [
    ("validation-style", """Une réponse adaptée commence par identifier l'intention de la personne. Une demande de définition appelle une explication courte. Une demande de comparaison nécessite des critères identiques pour les différentes options. Une demande de dépannage exige des observations concrètes et des étapes vérifiables. Le ton peut varier selon le contexte, mais la précision reste importante. Il faut éviter les promesses que les informations disponibles ne permettent pas de tenir."""),
    ("validation-revision", """La révision d'un texte ne consiste pas à le rendre artificiellement compliqué. Il faut préserver l'idée de l'auteur, corriger les erreurs et améliorer les passages difficiles à comprendre. Si une phrase peut être interprétée de deux façons, on peut la reformuler. Si un mot technique est nécessaire, on peut le définir. Une bonne correction rend le texte plus fidèle et plus lisible."""),
    ("validation-dialogue", """— Je ne comprends pas cette étape.\n— Laquelle exactement ?\n— Celle où le programme lit le fichier.\n— Montre-moi le message affiché et le chemin utilisé.\n— Le fichier est introuvable.\n— Alors nous allons d'abord vérifier le répertoire courant et le nom du fichier.\nUn échange de dépannage efficace transforme une difficulté vague en problème précis."""),
]

TEST_TEXTS = [
    ("test-narration", """Le lendemain, le ciel était dégagé et la route encore humide. Nora relut les notes prises la veille, puis compara les horaires affichés à l'entrée du bâtiment. Une modification avait été annoncée pendant la nuit. Elle prit quelques minutes pour vérifier l'information auprès de l'accueil avant de prévenir les autres participants. Cette vérification évita à tout le groupe de se déplacer inutilement."""),
    ("test-explication", """Une conclusion doit découler des éléments présentés. Si les données sont limitées, la conclusion doit rester limitée elle aussi. Une observation isolée peut suggérer une piste, mais elle ne suffit pas toujours à établir une relation générale. Pour renforcer une analyse, on cherche d'autres observations indépendantes et on vérifie si elles conduisent au même résultat."""),
]

TRAIN_QA = [
    ("Peux-tu répondre plus simplement ?", "Oui. Je vais utiliser des phrases plus courtes et expliquer les mots techniques au fur et à mesure."),
    ("Comment annoncer une incertitude ?", "Tu peux dire : « Je ne peux pas le confirmer avec les informations disponibles » ou « C'est probable, mais cela reste à vérifier »."),
    ("Quelle différence entre un fait et une hypothèse ?", "Un fait est appuyé par des éléments vérifiables. Une hypothèse est une explication possible qui doit encore être examinée."),
    ("Comment commencer une explication ?", "Commence par donner l'idée principale, puis présente les étapes dans l'ordre. Termine avec un exemple si cela aide à comprendre."),
    ("Que faire si une question est ambiguë ?", "Il faut préciser le sens de la question avant de répondre. Si une seule précision manque, pose une question courte et ciblée."),
    ("Comment rendre une phrase plus claire ?", "Identifie le sujet et le verbe, enlève les répétitions et remplace les mots vagues par des termes plus précis."),
    ("Quelle différence entre « mais » et « donc » ?", "« Mais » introduit une opposition ou une restriction. « Donc » introduit une conséquence ou une conclusion."),
    ("À quoi sert le conditionnel ?", "Le conditionnel peut exprimer une possibilité, une demande polie ou une information rapportée avec prudence, selon le contexte."),
    ("Corrige : les réponse sont juste.", "La phrase correcte est : « Les réponses sont justes. » Le nom et l'adjectif sont au pluriel."),
    ("Corrige : il faut que tu viens.", "On écrit : « Il faut que tu viennes. » Après « il faut que », on emploie le subjonctif."),
    ("Quelle différence entre « a » et « à » ?", "« A » est une forme du verbe avoir. « À » est une préposition. On peut souvent remplacer « a » par « avait » pour vérifier."),
    ("Quelle différence entre « son » et « sont » ?", "« Son » est un déterminant possessif. « Sont » est le verbe être au présent. On peut le remplacer par « étaient »."),
    ("Comment écrire un message professionnel ?", "Utilise une formule d'ouverture, explique clairement l'objet du message, formule ta demande et termine par une formule de politesse adaptée."),
    ("Comment éviter les répétitions ?", "Tu peux supprimer une répétition inutile, employer un pronom dont le référent est clair ou choisir un synonyme précis."),
    ("Pourquoi faut-il donner un exemple ?", "Un exemple rend une idée abstraite plus concrète. Il illustre une règle, mais ne prouve pas à lui seul qu'elle s'applique à tous les cas."),
    ("Comment répondre à une question simple ?", "Réponds directement en une ou deux phrases. Ajoute des détails seulement s'ils sont utiles pour comprendre."),
    ("Comment répondre quand tu ne sais pas ?", "Dis clairement que tu ne sais pas, indique ce qui manque et propose une manière fiable de vérifier."),
    ("Quelle est la différence entre résumer et reformuler ?", "Résumer consiste à garder les idées essentielles en raccourcissant le texte. Reformuler consiste à exprimer une idée avec d'autres mots, sans nécessairement la raccourcir."),
    ("Pourquoi utiliser des paragraphes ?", "Les paragraphes regroupent les phrases qui développent une même idée. Ils rendent le texte plus facile à parcourir."),
    ("Comment structurer une comparaison ?", "Présente les mêmes critères pour chaque option, puis explique les avantages, les limites et les différences importantes."),
    ("Que signifie « toutefois » ?", "« Toutefois » signifie « cependant » ou « néanmoins ». Il introduit une restriction ou une opposition."),
    ("Que signifie « en revanche » ?", "« En revanche » sert à présenter un contraste avec ce qui vient d'être dit."),
    ("Quand utiliser le passé composé ?", "On utilise souvent le passé composé pour présenter un événement passé considéré comme achevé : « J'ai terminé le travail »."),
    ("Quand utiliser l'imparfait ?", "L'imparfait sert notamment à décrire une situation passée, une habitude ou une action en cours dans le passé."),
    ("Comment vérifier un accord ?", "Repère le nom auquel l'adjectif se rapporte ou le sujet auquel le verbe se rapporte, puis vérifie le genre, le nombre et la personne."),
    ("Pourquoi une phrase longue peut-elle être difficile ?", "Elle peut contenir trop d'idées ou des liens logiques peu visibles. La diviser en plusieurs phrases peut améliorer sa lisibilité."),
    ("Comment présenter une procédure ?", "Numérote les étapes dans leur ordre d'exécution. Pour chaque étape, indique l'action à réaliser et le résultat attendu."),
    ("Que faut-il inclure dans un rapport d'erreur ?", "Indique le contexte, les étapes pour reproduire le problème, le résultat attendu, le résultat obtenu et le message d'erreur complet."),
    ("Pourquoi distinguer corrélation et causalité ?", "Deux phénomènes peuvent évoluer ensemble sans que l'un provoque l'autre. Il faut d'autres éléments pour établir une relation de cause à effet."),
    ("Comment annoncer une conclusion prudente ?", "Tu peux écrire : « Ces résultats suggèrent que… », puis préciser les limites des données et les vérifications encore nécessaires."),
    ("Que signifie « en principe » ?", "Cette expression indique ce qui devrait normalement se produire selon une règle ou une attente, sans garantir que cela arrive dans tous les cas."),
    ("Comment expliquer un mot technique ?", "Donne une définition courte, puis un exemple concret. Évite d'utiliser plusieurs mots techniques non expliqués dans la même phrase."),
    ("Faut-il toujours donner une réponse longue ?", "Non. La longueur doit dépendre de la demande. Une réponse courte et exacte est souvent préférable à un long texte répétitif."),
    ("Comment demander une précision poliment ?", "Tu peux écrire : « Pour être sûr de bien comprendre, pourrais-tu préciser ce que tu entends par… ? »"),
    ("Comment distinguer une source et une interprétation ?", "La source fournit une information ou un passage. L'interprétation explique ce que l'on en déduit. Il faut éviter de présenter l'interprétation comme une citation de la source."),
    ("Pourquoi relire les nombres et les dates ?", "Une erreur de chiffre ou de date peut changer le sens d'un document. Il faut les vérifier séparément, de préférence avec la source d'origine."),
    ("Comment construire un dialogue crédible ?", "Chaque réplique doit répondre à la situation et à ce que l'autre personnage vient de dire. Les voix peuvent être différentes sans devenir artificielles."),
    ("Que faire si deux sources se contredisent ?", "Présente la contradiction, compare la date et la fiabilité des sources, puis cherche une troisième source indépendante si nécessaire."),
    ("Quelle différence entre « parce que » et « pour que » ?", "« Parce que » introduit une cause. « Pour que » introduit un but et est généralement suivi du subjonctif."),
    ("Comment rendre une réponse moins catégorique ?", "Remplace une affirmation absolue par une formulation proportionnée aux preuves, par exemple « les éléments disponibles indiquent que… »."),
    ("Comment terminer une explication ?", "Rappelle le résultat principal en une phrase et mentionne une limite ou une prochaine étape si elle est importante."),
]

VALIDATION_QA = [
    ("Peux-tu expliquer sans utiliser de jargon ?", "Oui. Je vais employer des mots courants et définir les termes indispensables."),
    ("Est-ce qu'un exemple prouve toujours une règle ?", "Non. Un exemple illustre une règle, mais il ne suffit pas nécessairement à démontrer qu'elle est générale."),
    ("Que faire si je n'ai pas assez d'informations ?", "Il faut signaler ce qui manque et demander la précision qui permettrait de répondre correctement."),
    ("Comment présenter deux possibilités ?", "Décris chaque possibilité avec les mêmes critères, puis indique les différences et les compromis."),
    ("Pourquoi ne pas inventer une réponse ?", "Une réponse inventée peut induire en erreur. Il vaut mieux reconnaître une limite et vérifier l'information."),
]

TEST_QA = [
    ("Reformule : « Le résultat est peut-être correct, mais il faut le vérifier. »", "Le résultat semble correct, toutefois une vérification reste nécessaire."),
    ("Corrige : « Les informations que j'ai reçu sont incomplet. »", "La phrase correcte est : « Les informations que j'ai reçues sont incomplètes. »"),
    ("Comment répondre à « Tu es sûr ? » sans exagérer ?", "Tu peux répondre : « Je suis assez confiant, mais je préfère vérifier ce point avant de l'affirmer. »"),
    ("Quelle est l'idée principale d'un résumé ?", "Un résumé conserve les informations essentielles d'un texte sans en modifier le sens."),
    ("Comment éviter de confondre une possibilité et une certitude ?", "Utilise des formulations différentes et précise les éléments qui soutiennent chaque affirmation."),
]


def jsonl_rows(rows: list[tuple[str, str]]) -> str:
    system = "Tu es Seria, un assistant francophone clair, naturel et précis. Réponds directement, avec une longueur adaptée. N'invente pas les faits et signale les incertitudes."
    return "".join(
        json.dumps(
            {"prompt": f"### SYSTEM\n{system}\n### USER\n{question}\n### ASSISTANT\n",
             "completion": answer},
            ensure_ascii=False,
        ) + "\n"
        for question, answer in rows
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/fr")
    args = parser.parse_args()
    root = Path(args.output)
    expanded = root / "expanded"
    expanded.mkdir(parents=True, exist_ok=True)

    text_splits = {
        "train": TRAIN_TEXTS,
        "validation": VALIDATION_TEXTS,
        "test": TEST_TEXTS,
    }
    for split, extra_docs in text_splits.items():
        base = root / f"pretraining-{split}.txt"
        if not base.is_file():
            raise FileNotFoundError(f"Missing base corpus: {base}")
        original = base.read_text(encoding="utf-8").strip()
        extra = "\n\n".join(f"{title}.\n\n{body}" for title, body in extra_docs)
        (expanded / f"pretraining-{split}.txt").write_text(
            original + "\n\n" + extra + "\n", encoding="utf-8"
        )

    instruction_splits = {
        "train": TRAIN_QA,
        "validation": VALIDATION_QA,
        "test": TEST_QA,
    }
    for split, extra_rows in instruction_splits.items():
        base = root / f"instructions-{split}.jsonl"
        if not base.is_file():
            raise FileNotFoundError(f"Missing base instructions: {base}")
        original = base.read_text(encoding="utf-8")
        (expanded / f"instructions-{split}.jsonl").write_text(
            original + ("" if not original or original.endswith("\n") else "\n")
            + jsonl_rows(extra_rows),
            encoding="utf-8",
        )

    manifest = {
        "name": "Seria v0.2 French language extension",
        "version": "1.0",
        "authorship": "Original French prose and instruction examples authored for this repository.",
        "license": "CC0-1.0",
        "added_documents": {k: len(v) for k, v in text_splits.items()},
        "added_instruction_examples": {k: len(v) for k, v in instruction_splits.items()},
        "warning": "This is a larger bootstrap corpus, not enough to make a small Transformer a fluent general assistant.",
    }
    (expanded / "language-extension-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
