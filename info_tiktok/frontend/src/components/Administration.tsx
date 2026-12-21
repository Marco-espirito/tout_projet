import { useState } from "react";
import type { FormEvent } from "react";
import { api, post } from "../services/api";
import { useQuery } from "../hooks/useQuery";
import { Notice } from "./common";
import type { Channel, User } from "../types";

export function ChannelConnection({
  channel,
  onSaved,
}: {
  channel: Channel;
  onSaved: () => void;
}) {
  const [notice, setNotice] = useState("");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget,
      data = new FormData(form);
    try {
      await api(`/channels/${channel.id}/credentials`, {
        method: "PUT",
        body: JSON.stringify({
          access_token: data.get("token"),
          ...(data.get("account") ? { account_id: data.get("account") } : {}),
          ...(data.get("refresh")
            ? { refresh_token: data.get("refresh") }
            : {}),
        }),
      });
      form.reset();
      onSaved();
      setNotice("Connexion enregistrée et chiffrée.");
    } catch (error) {
      setNotice(
        error instanceof Error ? error.message : "Connexion impossible",
      );
    }
  }
  return (
    <details>
      <summary>Configurer la connexion {channel.name}</summary>
      <form onSubmit={save} className="form-grid">
        <label>
          Jeton d’accès autorisé
          <input name="token" type="password" autoComplete="off" required />
        </label>
        <label>
          Identifiant du compte
          <input name="account" required={channel.platform === "instagram"} />
        </label>
        <label>
          Jeton de renouvellement (facultatif)
          <input name="refresh" type="password" autoComplete="off" />
        </label>
        <button>Enregistrer la connexion</button>
      </form>
      {notice && <Notice>{notice}</Notice>}
    </details>
  );
}

export function TeamAdministration() {
  const users = useQuery<(User & { active: boolean })[]>("/users");
  const subscription = useQuery<{
    plan: string;
    monthly_video_limit: number;
    active: boolean;
  }>("/subscription");
  const [notice, setNotice] = useState("");
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget,
      data = new FormData(form);
    try {
      await post("/users", {
        email: data.get("email"),
        password: data.get("password"),
        role: data.get("role"),
      });
      form.reset();
      void users.refresh();
      setNotice("Utilisateur créé.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Création impossible");
    }
  }
  async function toggle(user: User & { active: boolean }) {
    try {
      await api(`/users/${user.id}`, {
        method: "PATCH",
        body: JSON.stringify({ active: !user.active, role: user.role }),
      });
      void users.refresh();
    } catch (error) {
      setNotice(
        error instanceof Error ? error.message : "Modification impossible",
      );
    }
  }
  return (
    <section className="panel prose">
      <h2>Équipe et quota</h2>
      {(notice || users.error) && <Notice>{notice || users.error}</Notice>}
      <p className="muted">
        Plan {subscription.data?.plan ?? "…"} ·{" "}
        {subscription.data?.monthly_video_limit ?? "…"} vidéos par mois. Les
        quotas se configurent sur le serveur par un administrateur.
      </p>
      {users.data?.map((user) => (
        <div className="channel-row" key={user.id}>
          <div>
            {user.email}
            <p className="muted small">
              {user.role} · {user.active ? "Actif" : "Désactivé"}
            </p>
          </div>
          <button className="secondary" onClick={() => toggle(user)}>
            {user.active ? "Désactiver" : "Activer"}
          </button>
        </div>
      ))}
      <form className="form-grid" onSubmit={create}>
        <label>
          Email
          <input type="email" name="email" required />
        </label>
        <label>
          Mot de passe initial
          <input
            type="password"
            name="password"
            minLength={12}
            autoComplete="new-password"
            required
          />
        </label>
        <label>
          Rôle
          <select name="role">
            <option value="editor">Éditeur</option>
            <option value="admin">Administrateur</option>
          </select>
        </label>
        <button>Ajouter un utilisateur</button>
      </form>
    </section>
  );
}
