# Analyse du projet — 17 septembre 2026

## Architecture

Monorepo TypeScript : administration React 18/Vite, boutique React/Vite et API Express 4 avec Prisma/PostgreSQL. L'administration gère produits, commandes, achats, stocks et membres. L'authentification comprend rôles ADMIN/MEMBER, access tokens en mémoire, refresh tokens en cookies HttpOnly, révocation de sessions, verrouillage après échecs, CSRF et double authentification TOTP.

## Travaux de publication

Configuration Vercel à la racine, build des trois applications, administration à la racine, boutique sous /boutique/ et API sous /api/. Les interfaces appellent l'API du même domaine en production. Le proxy Vercel et ses origines sont pris en compte. PostgreSQL Neon gratuit est dédié à cette application ; 12 migrations ont été appliquées. Les secrets sont stockés dans Vercel, et les accès administrateur locaux dans un fichier exclu de Git.

Les dépendances ont reçu les mises à jour compatibles proposées par npm audit fix. Prisma CLI et client sont alignés sur 6.12.0. Les fichiers compilés de la boutique ont été retirés du suivi Git. Vitest ne collecte plus les tests JavaScript compilés dans dist.

## Vérifications

- Compilation des trois applications réussie localement et sur Vercel.
- Production : https://dashboard-e-commerce-gamma.vercel.app ; pages, fichiers statiques, santé API, catalogue, connexion, routes authentifiées, renouvellement et déconnexion vérifiés (HTTP 200).
- 135 tests d'intégration réussis dans un schéma PostgreSQL isolé (deployment_tests).
- Aucun problème high/critical restant dans les trois audits npm après correction.
- Alertes modérées restantes : outils Vitest (3 entrées) et React Router (2 entrées). La résolution proposée pour React Router nécessite une migration majeure, non incluse ici.
- Le bundle principal de l'administration dépasse 500 kB minifié ; le chargement différé des pages serait une amélioration utile.

## Points à renforcer

1. **Stock de la boutique** — dans server/src/routes/shop.routes.ts, la commande lit un stock puis écrit une valeur absolue. Deux transactions concurrentes peuvent partir du même stock. Des lignes répétant le même produit peuvent aussi produire un décompte incorrect. Regrouper les quantités par produit et employer une décrémentation atomique conditionnelle, avec tests de concurrence.
2. **Commandes publiques** — l'endpoint de commande est public et ne dispose pas d'une limitation dédiée. Ajouter une protection contre les abus et borner la taille du panier avant une ouverture commerciale.
3. **Couverture** — les 135 tests couvrent notamment authentification, membres, sessions, produits, recherche, statistiques, inventaire et 2FA. La boutique mérite des tests dédiés, notamment sur le stock et les commandes.
4. **Limitation de connexion** — le limiteur Express utilise la mémoire du processus et ne constitue pas une limite globale entre instances serverless. Le verrouillage de compte en base reste actif.

Ces points proviennent d'une revue ciblée et ne constituent pas un audit de sécurité exhaustif. Aucune donnée commerciale locale n'a été importée dans la nouvelle base.
