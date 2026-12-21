import express from "express";
import cors from "cors";
import dotenv from "dotenv";

dotenv.config();

const app = express();
app.use(cors());
app.use(express.json());

const AI_PROVIDER = process.env.AI_PROVIDER || "groq";

const OLLAMA_URL = "http://localhost:11434/api/generate";
const OLLAMA_MODEL = "qwen2.5-coder:7b";

const GROQ_URL = "https://api.groq.com/openai/v1/chat/completions";
const GROQ_MODEL = "llama-3.3-70b-versatile";
const GROQ_API_KEY = process.env.GROQ_API_KEY;

console.log(`🤖 Provider IA actif : ${AI_PROVIDER}`);

async function streamCompletion(promptText: string, res: express.Response) {
  if (AI_PROVIDER === "ollama") {
    const ollamaRes = await fetch(OLLAMA_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: OLLAMA_MODEL, prompt: promptText, stream: true }),
    });
    if (!ollamaRes.ok || !ollamaRes.body) throw new Error(`Ollama statut ${ollamaRes.status}`);
    const reader = ollamaRes.body.getReader();
    const decoder = new TextDecoder();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      const lines = chunk.split("\n").filter((l) => l.trim());
      for (const line of lines) {
        try {
          const json = JSON.parse(line);
          if (json.response) res.write(json.response);
        } catch {}
      }
    }
  } else {
    const groqRes = await fetch(GROQ_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${GROQ_API_KEY}`,
      },
      body: JSON.stringify({
        model: GROQ_MODEL,
        messages: [{ role: "user", content: promptText }],
        stream: true,
      }),
    });
    if (!groqRes.ok || !groqRes.body) {
      const errText = await groqRes.text();
      throw new Error(`Groq statut ${groqRes.status} : ${errText}`);
    }
    const reader = groqRes.body.getReader();
    const decoder = new TextDecoder();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      const lines = chunk.split("\n").filter((l) => l.startsWith("data: "));
      for (const line of lines) {
        const data = line.replace("data: ", "").trim();
        if (data === "[DONE]") continue;
        try {
          const json = JSON.parse(data);
          const token = json.choices?.[0]?.delta?.content;
          if (token) res.write(token);
        } catch {}
      }
    }
  }
}

app.get("/", (_req, res) => {
  res.send(`✅ Serveur opérationnel (provider : ${AI_PROVIDER})`);
});

// ----- Génération -----
app.post("/generate", async (req, res) => {
  const { prompt } = req.body;
  if (!prompt || !prompt.trim()) {
    return res.status(400).json({ error: "Le prompt est vide" });
  }

  const systemPrompt = `Tu es un expert en développement web. Génère un site web complet en HTML/CSS pour la demande suivante : "${prompt}"

Règles strictes :
- Un seul fichier HTML complet et valide
- Inclure Tailwind CSS via le CDN : <script src="https://cdn.tailwindcss.com"></script>
- Pour les images, utilise des URLs au format : https://placehold.co/600x400?text=Image
- Design moderne, propre et responsive
- Sections bien délimitées avec des id uniques (ex: id="hero", id="features", id="contact")
- Commence IMPÉRATIVEMENT ta réponse par <!DOCTYPE html> et termine par </html>, rien avant, rien après.
- Chaque balise HTML doit être complète et valide, jamais de balise sans nom comme "<".
- N'utilise JAMAIS de balises obsolètes comme <font> ou <center>.
- Les classes Tailwind sont TOUJOURS en ANGLAIS, jamais en français.
- Réponds UNIQUEMENT avec le code HTML brut, sans explication, sans backticks.`;

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Transfer-Encoding", "chunked");

  try {
    await streamCompletion(systemPrompt, res);
    res.end();
  } catch (error) {
    console.error("Erreur génération :", error);
    res.write("\n<!-- Erreur lors de la génération -->");
    res.end();
  }
});

// ----- Modification de STYLE (renvoie du CSS inline) -----
app.post("/style-element", async (req, res) => {
  const { elementHtml, instruction } = req.body;
  if (!elementHtml || !instruction?.trim()) {
    return res.status(400).json({ error: "Élément ou instruction manquant" });
  }

  const prompt = `Tu es un expert CSS. Voici un élément HTML :
${elementHtml}

L'utilisateur veut : "${instruction}"

Réponds UNIQUEMENT avec un objet JSON (aucun texte autour, pas de backticks) au format exact :
{"styles": {"propriete-css": "valeur"}}

Pour les couleurs, utilise les noms CSS anglais standard (le navigateur les comprend) :
- rouge → "red", bleu → "blue", vert → "green", jaune → "yellow", orange → "orange"
- noir → "black", blanc → "white", gris → "gray", rose → "pink", violet → "purple"
- marron → "brown", turquoise → "teal", marine → "navy"

Exemples :
- "mets le texte en vert" → {"styles": {"color": "green"}}
- "fond bleu" → {"styles": {"background-color": "blue"}}
- "texte en gras" → {"styles": {"font-weight": "bold"}}
- "texte plus grand" → {"styles": {"font-size": "3rem"}}
- "centre le texte" → {"styles": {"text-align": "center"}}
- "marge en bas" → {"styles": {"margin-bottom": "2rem"}}

Règles :
- Utilise le NOM CSS exact de la couleur demandée, pas un autre. Si on demande "vert", écris "green", PAS "blue".
- Ne touche PAS au texte. Donne seulement des propriétés CSS.`;

  const chunks: string[] = [];
  const fakeRes = {
    write: (s: string) => chunks.push(s),
    setHeader: () => {},
    end: () => {},
  } as unknown as express.Response;

  try {
    await streamCompletion(prompt, fakeRes);
    let raw = chunks.join("");
    raw = raw.replace(/```json\s*/gi, "").replace(/```/g, "").trim();
    const start = raw.indexOf("{");
    const end = raw.lastIndexOf("}");
    if (start === -1 || end === -1) throw new Error("Pas de JSON trouvé");
    const parsed = JSON.parse(raw.slice(start, end + 1));
    res.json({ styles: parsed.styles || {} });
  } catch (error) {
    console.error("Erreur style-element :", error);
    console.error("Réponse brute de l'IA :", chunks.join(""));
    res.status(500).json({ error: "Impossible de déterminer le style" });
  }
});

const PORT = process.env.PORT || 3001;
app.listen(PORT, () => {
  console.log(`✅ Serveur démarré sur http://localhost:${PORT}`);
});