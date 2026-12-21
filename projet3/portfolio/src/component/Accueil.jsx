import { useState } from "react";
export default function Navbar() {
  const [open, setOpen] = useState(false);
  return <header className="site-header">
    <a className="wordmark" href="#home" onClick={() => setOpen(false)}>MARC DANON<span>®</span></a>
    <nav aria-label="Navigation principale" className="nav-pill">
      <a href="#projects">Projets</a><a href="#skills">Expertises</a><a className="nav-contact" href="#contact">Parlons projet ↗</a>
    </nav>
    <span className="header-note"><i className="status-dot" /> Ouvert aux opportunités</span>
    <button className="menu-toggle" aria-label={open ? "Fermer le menu" : "Ouvrir le menu"} aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen(!open)}>{open ? "Fermer −" : "Menu +"}</button>
    {open && <nav id="mobile-nav" className="mobile-nav" aria-label="Navigation mobile">{[["Projets", "projects"], ["Expertises", "skills"], ["Contact", "contact"]].map(([label, id]) => <a key={id} href={`#${id}`} onClick={() => setOpen(false)}>{label} ↗</a>)}</nav>}
  </header>;
}

