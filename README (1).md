# Kit backend Mobi’501

8 prompts (core + 7 modules), instructions communes et contrat de 63 opérations JSON, plus Swagger HTML.

Ordre : core et accounts (modèle utilisateur avant migration), registry minimal, puis control/mobility/notifications en parallèle, analytics, ai_agents. Fusionner les fondations tôt. Fournir à chaque assistant le plan v2, les instructions communes, le contrat API et son prompt. Les exemples ne sont pas des sorties observées : les tests doivent les confirmer sur le code réel.

Décisions proposées : enveloppe de pagination, erreurs, routes complémentaires, JWT avec rotation, cache 24 h, champs et droits à valider. Aucun backend n'a été exécuté dans cette livraison.
