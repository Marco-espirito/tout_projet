import postgres from 'postgres';

const connection = process.env.DATABASE_URL;
if (!connection) throw new Error('DATABASE_URL is required');
const email = process.argv[2];
if (!email)
  throw new Error('Usage: tsx scripts/grant-platform-staff.ts <email>');

const sql = postgres(connection, { max: 1, onnotice: () => undefined });

try {
  const [user] = await sql<Array<{ id: string }>>`
    select id from users where email = ${email} limit 1`;
  if (!user) throw new Error(`Aucun utilisateur avec l'email ${email}`);

  const organizationId = await sql.begin(async (transaction) => {
    const memberships = await transaction<
      Array<{ organizationId: string; role: string }>
    >`select organization_id as "organizationId", role from memberships where user_id = ${user.id}`;
    if (memberships.length !== 1 || memberships[0].role !== 'OWNER')
      throw new Error(
        'Conversion refusée : ce compte doit être propriétaire d’une seule organisation. Utilisez un compte Agence distinct si plusieurs espaces sont liés.',
      );
    const selectedId = memberships[0].organizationId;
    await transaction`update organizations set is_agency = true where id = ${selectedId}`;
    await transaction`insert into platform_staff (user_id) values (${user.id}) on conflict do nothing`;
    return selectedId;
  });

  console.log(
    `${email} est maintenant membre de l'équipe Agence (platform_staff).`,
  );
  console.log(`Organisation Agence : ${organizationId}`);
} finally {
  await sql.end();
}
