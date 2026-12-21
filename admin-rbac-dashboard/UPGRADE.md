# Mise à jour — Tableau de bord e-commerce

Cette version ajoute un **dashboard de stats** par-dessus le système RBAC :
nouveaux modèles (`Product`, `Order`, `OrderItem`), données de démo, et une
interface admin réorganisée avec une sidebar.

## Comment appliquer la mise à jour

Décompresse cette archive **par-dessus ton dossier `projet_5_admin`**
(ton `server/.env` n'est pas dans l'archive, il sera donc préservé).

### 1. Backend

```bash
cd server
npm install
npm run prisma:migrate     # nom de migration : "ecommerce"
npm run seed:demo          # génère produits + ~110 commandes sur 6 mois
npm run dev
```

> Ton admin existant et tes membres ne sont pas touchés : la migration
> ne fait qu'**ajouter** les nouvelles tables.

### 2. Frontend

```bash
cd client
npm install                # installe recharts (graphiques)
npm run dev
```

## Ce qui change

**Backend**
- `prisma/schema.prisma` : modèles `Product`, `Order`, `OrderItem` + enum `OrderStatus`
- `src/routes/stats.routes.ts` : `GET /api/stats/overview` (admin only)
- `src/scripts/seed-demo.ts` : données de démonstration
- nouveau script `npm run seed:demo`

**Frontend**
- L'espace admin a maintenant une **sidebar** avec 2 pages :
  - `/admin` → **Tableau de bord** (KPIs, graphique du CA, top produits, stock faible, commandes récentes)
  - `/admin/equipe` → **Équipe** (l'ancienne gestion des membres)
- L'espace membre est inchangé

## Tester

1. Connecte-toi en admin → tu arrives directement sur le **tableau de bord**
   rempli avec les données de démo.
2. Clique sur **Équipe** dans la sidebar → tu retrouves la gestion des membres.
3. Relance `npm run seed:demo` à tout moment pour régénérer des données
   fraîches (ça remplace les anciennes commandes/produits, pas les comptes).
