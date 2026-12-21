import { useState } from "react";
import { motion as Motion, useReducedMotion } from "framer-motion";
export default function Hero() {
  const reduced = useReducedMotion();
  const [paused, setPaused] = useState(false);
  return <section className="hero section-shell" id="home">
    <div className="hero-kicker"><span>CRÉER. CONNECTER. SIMPLIFIER.</span><span>WEB & DATA / PORTFOLIO</span></div>
    <h1 aria-label="Marc Danon"><span className="title-line"><Motion.span aria-hidden="true" className="outline-text" initial={reduced ? false : { y: "110%" }} animate={{ y: 0 }} transition={{ duration: 1, ease: [0.2, 0.75, 0.25, 1] }}>MARC</Motion.span></span><span className="title-line"><Motion.span aria-hidden="true" initial={reduced ? false : { y: "110%" }} animate={{ y: 0 }} transition={{ duration: 1, delay: 0.14, ease: [0.2, 0.75, 0.25, 1] }}>DANON<span className="accent">.</span></Motion.span></span></h1>
    <div className="hero-bottom">
      <div className="hero-intro"><span className="eyebrow">DU CONCEPT À L’EXPÉRIENCE</span><h2>Développeur Full-Stack<br />& Data Analyst.</h2><p>Je transforme les idées et les données en applications utiles, intuitives et concrètes.</p><a className="pill dark" href="#projects">Explorer mes projets <span>↗</span></a></div>
      <figure className="hero-portrait"><img src="/images/marc-danon.jpeg" alt="Portrait de Marc Danon, développeur full-stack et data analyst" width="1076" height="1462" fetchPriority="high" /><figcaption>MARC DANON / WEB & DATA</figcaption></figure>
      <div className="hero-aside"><span className="availability"><i className="status-dot" /> Disponible pour<br />alternance & missions</span><a href="https://github.com/Marco-espirito" target="_blank" rel="noreferrer">GitHub ↗</a><a href="#skills">Mes expertises ↗</a><a className="scroll-cue" href="#projects">DÉFILER POUR EXPLORER ↓</a></div>
    </div>
        <div className="technology-band">
      <div className={`tech-strip${paused ? " is-paused" : ""}`} role="region" aria-label="Technologies">
        <div className="tech-track">
          {[0, 1].map(copy => <div className="tech-group" key={copy} aria-hidden={copy === 1 ? true : undefined}>
            {["REACT", "PYTHON", "NODE.JS", "POSTGRESQL", "POWER BI"].map(technology => <span className="tech-item" key={technology}><span>{technology}</span><b aria-hidden="true">✳</b></span>)}
          </div>)}
        </div>
      </div>
      {!reduced && <button className="tech-pause" onClick={() => setPaused(value => !value)} aria-pressed={paused} aria-label={paused ? "Reprendre le défilement des technologies" : "Mettre en pause le défilement des technologies"}>{paused ? "Reprendre ▶" : "Pause Ⅱ"}</button>}
    </div>
  </section>;
}




