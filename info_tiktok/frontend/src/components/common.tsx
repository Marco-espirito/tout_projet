import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import type { NewsEvent } from "../types";
import { formattedScore } from "../services/api";

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="notice" role="status">
      {children}
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function Badge({ status }: { status: string }) {
  return <span className={`badge ${status}`}>{status}</span>;
}
export function EventsTable({ events }: { events: NewsEvent[] }) {
  return events.length ? (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Importance</th>
            <th>Actualité</th>
            <th>Confiance</th>
            <th>Sources</th>
            <th>Statut</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id}>
              <td>
                <strong className="score">
                  {formattedScore(event.importance_score)}
                </strong>
              </td>
              <td>
                <Link to={"/events/" + event.id} className="headline">
                  {event.title}
                </Link>
                <div className="muted meta">
                  {event.country ?? "Pays à identifier"} ·{" "}
                  {event.category ?? "Non classé"}{" "}
                  {event.breaking && <span className="breaking">BREAKING</span>}
                </div>
              </td>
              <td>
                {formattedScore(event.confidence_score)}
                {event.confidence_score !== null ? " %" : ""}
              </td>
              <td>{event.source_count ?? 0}</td>
              <td>
                <Badge status={event.status} />
              </td>
              <td>
                <Link
                  aria-label="Ouvrir l’événement"
                  to={"/events/" + event.id}
                >
                  <ArrowUpRight size={18} />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty>
      Aucun événement pour le moment. Configurez vos sources et lancez une
      collecte.
    </Empty>
  );
}
export function date(value: string | null) {
  return value ? new Date(value).toLocaleString("fr-FR") : "Date inconnue";
}
