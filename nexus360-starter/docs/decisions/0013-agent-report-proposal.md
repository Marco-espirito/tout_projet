# Proposition de rapport par le Super Agent

En mode simple, le Super Agent peut retourner un objet JSON avec deux champs stricts, `request` égal à `report.preview` et `answer` contenant la réponse. Le worker utilise le profil, le mode, la mission et le propriétaire déjà enregistrés. Une sortie invalide reste du texte. Les autres profils et les étapes de collaboration produisent uniquement du texte.

La fin de mission et la proposition sont écrites dans une même transaction. Le verrou des actions est pris avant celui de la mission. Une annulation concurrente confirmée prévaut. Le contrôle de l’état terminal empêche un deuxième traitement. Les quotas limitent les aperçus et une saturation conserve la réponse avec une indication. Le journal conserve la corrélation et les identifiants.

La proposition utilise le parcours humain de rapport privé. Le propriétaire examine le document exact et peut refuser ou approuver sous dix minutes. La création SQL vérifie l’empreinte et la source et partage la transaction de décision. Une répétition de décision retrouve le même artefact. Aucun effet distant n’est activé. Pour un futur outil externe, une transaction SQL ne suffit pas à garantir l’unicité après une panne réseau. Avant activation, prévoir une clé d’idempotence reconnue du destinataire et la réconciliation des résultats incertains avant toute répétition.
