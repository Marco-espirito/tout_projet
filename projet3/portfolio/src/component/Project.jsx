import { useEffect, useRef, useState } from "react";
import PROJECTS from "./projects-data";
const FILTERS = [
  { label: "Tous les projets", ids: null },
  { label: "Web & produits", ids: ["boutique", "admin-commerce", "parfums-promos", "recrutement", "eden-talents"] },
  { label: "Data & IA", ids: ["brvm", "superdata", "shazam-movie", "fraud-detection", "superbot", "dashboard-data"] },
  { label: "Automatisation", ids: ["jobapply"] },
];
const ORDER = ["recrutement", "superbot", "eden-talents", "brvm", "fraud-detection", "admin-commerce", "dashboard-data", "jobapply", "superdata", "boutique", "shazam-movie", "parfums-promos"];
export default function Projects() {
  const [filter, setFilter] = useState(0);
  const [all, setAll] = useState(false);
  const [active, setActive] = useState(null);
  const filtered = ORDER.map(id => PROJECTS.find(p => p.id === id)).filter(p => !FILTERS[filter].ids || FILTERS[filter].ids.includes(p.id));
  const visible = all || filter !== 0 ? filtered : filtered.slice(0, 4);
  return <section className="projects section-shell" id="projects">
    <div className="section-heading"><h2><span>/</span>PROJETS CHOISIS</h2><p>Des idées mises en pratique.<br />Du web, de la data, de l’expérimentation.</p></div>
    <div className="project-toolbar"><div className="filters" aria-label="Filtrer les projets">{FILTERS.map((item, index) => <button key={item.label} onClick={() => setFilter(index)} aria-pressed={filter === index} className={filter === index ? "selected" : ""}>{item.label}</button>)}</div><span className="project-count">{String(filtered.length).padStart(2, "0")} PROJETS</span></div>
    <div className="project-grid">{visible.map((project) => <article className={`project-card project-${project.id}`} key={project.id}>
      <button className="project-open" onClick={() => setActive(project)} aria-label={`Découvrir ${project.title}`}>
        <div className={`project-cover${project.screenshot ? " is-screenshot" : ""}`}><img src={project.image} alt={project.screenshot ? `Aperçu public de ${project.title}` : ""} loading="lazy" /><span className="project-status">{project.status}</span>{!project.screenshot && <div className="project-cover-type"><small>{project.category}</small><strong>{project.mark}<span>®</span></strong><span className="cover-subtitle">{project.subtitle}</span></div>}<span className="project-arrow" aria-hidden="true">↗</span></div>
        <div className="project-caption"><h3>{project.title}</h3><span>{project.tags.slice(0, 2).join(" / ")}</span></div><p className="project-description">{project.subtitle}</p>
      </button>
      {project.demo && <div className="project-live"><span>{project.access}</span><a href={project.demo} target="_blank" rel="noreferrer" aria-label={`Voir le site de ${project.title}`}>Voir le site ↗</a></div>}
    </article>)}</div>
    {filter === 0 && <button className="pill outline more-projects" onClick={() => setAll(!all)} aria-expanded={all}>{all ? "Réduire la sélection" : `Voir les ${PROJECTS.length} projets`}<span>{all ? "−" : "+"}</span></button>}
    {active && <ProjectDialog project={active} onClose={() => setActive(null)} />}
  </section>;
}
function ProjectDialog({ project, onClose }) {
  const dialogRef = useRef(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    const previousFocus = document.activeElement;
    const overflow = document.body.style.overflow;
    dialog.showModal();
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = overflow; dialog.close(); previousFocus?.focus(); };
  }, []);
  return <dialog ref={dialogRef} className="project-dialog" aria-labelledby="dialog-title" onCancel={onClose} onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="dialog-content"><button autoFocus className="dialog-close" aria-label="Fermer le projet" onClick={onClose}>✕</button><span className="eyebrow">{project.category} / {project.status}</span><h2 id="dialog-title">{project.title}</h2><p className="dialog-subtitle">{project.subtitle}</p><img className="dialog-image" src={project.image} alt={`Illustration de ${project.title}`} /><div className="tags">{project.tags.map(tag => <span key={tag}>{tag}</span>)}</div><div className="dialog-details"><div><h3>Objectif</h3><p>{project.objective}</p></div><div><h3>Fonctionnalités {project.status === "À développer" ? "prévues" : "présentées"}</h3><p>{project.impact}</p></div></div>{project.demo && <div className="dialog-live"><a className="pill dark" href={project.demo} target="_blank" rel="noreferrer">Voir le site ↗</a><span>{project.access}</span></div>}{project.repo && <a className="pill dark" href={project.repo} target="_blank" rel="noreferrer">Voir le dépôt GitHub ↗</a>}</div>
  </dialog>;
}
