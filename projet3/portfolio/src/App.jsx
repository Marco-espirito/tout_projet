import { MotionConfig } from "framer-motion";
import PageAnimations from "./component/PageAnimations";
import Navbar from "./component/Accueil";
import Hero from "./component/Hero";
import Projects from "./component/Project";
import Skills from "./component/Competence";
import "./App.css";

export default function App() {
  return <MotionConfig reducedMotion="user">
    <a className="skip-link" href="#main">Aller au contenu</a>
    <PageAnimations /><Navbar />
    <main id="main"><Hero /><Projects /><Skills />
      <section className="contact section-shell" id="contact">
        <span className="eyebrow"><i className="status-dot" /> Disponible pour alternance & missions</span>
        <h2>UN PROJET<br />EN TÊTE<span className="outline-text"> ?</span></h2>
        <p>Une application à construire, des données à explorer.<br />Et si on imaginait la suite ensemble ?</p>
        <a className="pill dark" href="mailto:marcdanon0@gmail.com">Discutons de ton projet <span>↗</span></a><a className="contact-email" href="mailto:marcdanon0@gmail.com">marcdanon0@gmail.com</a>
        <div className="contact-bottom"><span>Développement web · Data · Automatisation</span><a href="#home">Retour en haut ↑</a></div>
      </section>
    </main>
    <footer><a href="#home">MARC DANON<span className="accent">®</span></a><span>Conçu avec React. Animé par la curiosité.</span><span>© {new Date().getFullYear()}</span></footer>
  </MotionConfig>;
}


