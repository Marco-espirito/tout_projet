# Espace Agence (rôle Admin global)

Nexora distingue trois entités : le **Candidat** (auto-inscrit, son propre profil), le **Client** (une organisation qui recrute, gère ses propres postes/opportunités/entretiens), et l'**Agence** — l'équipe interne Nexora, transverse à toutes les organisations clientes, qui propose des candidats du vivier aux clients. Un candidat n'a jamais accès à un client ; un client ne voit que les candidats explicitement proposés par l'Agence.

## Ce qui existe

- `platform_staff` : table qui marque un utilisateur comme membre de l'équipe Agence, indépendamment de toute organisation (`migrations/014_agency_admin.sql`).
- `migrations/015_agency_visibility.sql` limite le vivier aux profils candidats et la liste des clients aux organisations recruteurs ; elle préserve la migration 014, qui peut déjà avoir été appliquée.
- `organizations.is_agency` : marque l'organisation « maison » de l'agence. Seule une organisation `is_agency = true` peut créer des candidats directement (`POST /api/candidates`) — les organisations clientes reçoivent leurs candidats uniquement via une proposition de l'Agence.
- Espace **Agence** dans l'interface (visible uniquement si `isPlatformStaff`) :
  - Onglet **Candidats** : vivier des profils auto-inscrits (`GET /api/agency/candidates`), avec un bouton « Proposer » qui choisit un client et, optionnellement, une opportunité ouverte de ce client.
  - Onglet **Clients** : liste des organisations clientes, plan et sièges utilisés (`GET /api/agency/organizations`).
- `POST /api/agency/propose` : crée (ou retrouve, de façon idempotente) une fiche candidat dans l'organisation cliente, journalise la proposition (`candidate_proposals`), et crée une candidature (`applications`, étape `TO_APPLY`) si une opportunité a été choisie — elle apparaît alors immédiatement dans le Pipeline existant du client, sans changement côté client.
- Le client garde l'entière main sur ses postes ouverts, ses opportunités et la planification de ses entretiens — rien ne change de ce côté.

## Créer le compte Agence

Le formulaire d'inscription public (`/`) n'a que deux types de compte — Candidat et Client (« Je cherche un emploi » / « Je recrute ») — il n'y a donc **aucun chemin public** pour obtenir un accès Agence. Le compte Admin/Agence s'enregistre directement en base, avec un script :

```bash
NODE_OPTIONS=--conditions=react-server DATABASE_URL="..." \
  npx tsx scripts/create-agency-admin.ts admin@example.com "MotDePasseSolide123!" "Nom affiché"
```

(ou `npm run agency:create-admin -- admin@example.com "MotDePasseSolide123!"`)

Crée l'utilisateur, son organisation (`is_agency = true`) et la ligne `platform_staff` en une seule fois ; refuse si l'e-mail existe déjà (créez alors un compte distinct pour l'Agence, ou utilisez la commande ci-dessous pour convertir un compte existant). Ensuite, connexion normale via le formulaire de connexion (pas d'inscription) avec cet e-mail/mot de passe.

### Convertir un compte existant (déjà créé via le formulaire)

Si votre propre compte a été créé via « Je recrute » avant que ce mécanisme n'existe :

```bash
DATABASE_URL="..." npx tsx scripts/grant-platform-staff.ts votre@email.com
```

Ce script marque l'utilisateur comme `platform_staff` et son unique organisation, dont il doit être `OWNER`, comme `is_agency = true`. Il refuse un compte lié à plusieurs organisations pour éviter de transformer un client en agence par accident. Dans ce cas, créer un compte Agence distinct. Sans conversion, l'organisation existante ne peut plus créer de candidats directement après la migration 014.

## Limites actuelles (v1)

- Aucune interface pour gérer qui est membre de l'équipe Agence — passe par les scripts `create-agency-admin.ts` / `grant-platform-staff.ts`.
- Les listes clientes, les accès directs aux candidats, candidatures et entretiens filtrent les candidats historiques non proposés. Les anciennes données restent en base : aucune suppression automatique n'est effectuée.
- Le CV principal PDF est téléchargeable par l'Agence via une route contrôlée qui vérifie le profil, l'organisation source et le document avant de lire son contenu.
- Le matching algorithmique offres/CV et les automatisations existants ne sont pas reliés au mécanisme de proposition — ce sont deux systèmes distincts pour l'instant.
- Pas de notification automatique au client quand un candidat lui est proposé (à ajouter si besoin, via `lib/server/notifications.ts`).
