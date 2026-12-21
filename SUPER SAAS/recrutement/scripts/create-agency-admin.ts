// Crée un compte Agence (Admin global) directement en base, sans jamais
// passer par le formulaire d'inscription public — celui-ci n'accepte que
// accountType CANDIDATE/RECRUITER, il n'y a donc aucun chemin public pour
// obtenir un accès Agence. Utilisation :
//   NODE_OPTIONS=--conditions=react-server \
//     DATABASE_URL="..." npx tsx scripts/create-agency-admin.ts <email> <password> [nom]
import postgres from 'postgres';
import { hashPassword } from '../lib/server/security';

const connection = process.env.DATABASE_URL;
if (!connection) throw new Error('DATABASE_URL is required');
const [email, password, name] = process.argv.slice(2);
if (!email || !password)
  throw new Error(
    'Usage: tsx scripts/create-agency-admin.ts <email> <password> [nom]',
  );
if (password.length < 12)
  throw new Error('Le mot de passe doit contenir au moins 12 caractères');

const sql = postgres(connection, { max: 1, onnotice: () => undefined });

function slugify(value: string) {
  return (
    value
      .toLowerCase()
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '') || 'agence'
  );
}

try {
  const [existing] = await sql`select 1 from users where email = ${email}`;
  if (existing)
    throw new Error(
      `Un compte existe déjà avec ${email} — utilisez scripts/grant-platform-staff.ts pour lui donner l'accès Agence`,
    );

  const passwordHash = await hashPassword(password);
  const [organization] = await sql<Array<{ id: string }>>`
    insert into organizations (name, slug)
    values (${name ? `Agence ${name}` : 'Nexora Agence'}, ${`${slugify(name ?? 'nexora-agence')}-${crypto.randomUUID().slice(0, 8)}`})
    returning id`;
  const [user] = await sql<Array<{ id: string }>>`
    insert into users (name, email, password_hash, email_verified_at)
    values (${name ?? 'Agence Nexora'}, ${email}, ${passwordHash}, now())
    returning id`;
  await sql`insert into memberships (organization_id, user_id, role) values (${organization.id}, ${user.id}, 'OWNER')`;
  await sql`insert into platform_staff (user_id) values (${user.id})`;
  await sql`update organizations set is_agency = true where id = ${organization.id}`;

  console.log(`Compte Agence créé pour ${email}.`);
  console.log(`Organisation : ${organization.id} (is_agency = true)`);
} finally {
  await sql.end();
}
