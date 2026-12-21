const SERVICES = [
  { title: "DÉVELOPPEMENT WEB", text: "Des interfaces lisibles et réactives, pensées pour les usages du quotidien. Du parcours utilisateur au déploiement de l’application.", stack: "React / Vite / Tailwind CSS / Framer Motion", project: "Mini-boutique, Dashboard e-commerce sécurisé" },
  { title: "API & BACK-END", text: "La logique derrière l’expérience : API, authentification, données et intégrations pour donner vie à un produit complet.", stack: "Node / Express / Django / Spring Boot / PostgreSQL / MySQL", project: "BRVM Explorer, Mini-boutique" },
  { title: "DATA & INTELLIGENCE ARTIFICIELLE", text: "Préparer, analyser et rendre les données compréhensibles. Concevoir des outils qui relient exploration, visualisation et intelligence artificielle.", stack: "Python / Pandas / NumPy / Power BI / Tableau / Seaborn", project: "SuperData Atelier, Shazam Movie" },
  { title: "AUTOMATISATION & OUTILLAGE", text: "Automatiser les tâches répétitives et structurer les flux de données pour passer moins de temps à collecter, et plus de temps à agir.", stack: "Docker / Git / GitHub Actions / Playwright / CI/CD", project: "JobApply Dashboard, Parfums Promos" },
];
export default function Skills() {
  return <section className="services section-shell" id="skills"><div className="section-heading"><h2><span>/</span>EXPERTISES</h2><p>Une idée, plusieurs savoir-faire.<br />La technique au service de l’usage.</p></div>
    <div className="service-list">{SERVICES.map((service, index) => <details className="service" key={service.title} open={index === 0 ? true : undefined}><summary><span className="service-number">0{index + 1}</span><h3>{service.title}</h3><span className="service-toggle" aria-hidden="true">↗</span></summary><div className="service-detail"><p>{service.text}</p><div><span className="eyebrow">OUTILS & TECHNOLOGIES</span><p>{service.stack}</p><span className="eyebrow">EN PRATIQUE</span><p>{service.project}</p><a href="#projects">Explorer les projets ↗</a></div></div></details>)}</div>
    <div className="manifesto"><span className="eyebrow">MON APPROCHE</span><p>Du code solide.<br />Des données lisibles.<br /><span>Des idées qui prennent vie.</span></p><a className="pill light" href="#contact">Construisons la suite ↗</a><span className="manifesto-star" aria-hidden="true">✳</span></div>
  </section>;
}
