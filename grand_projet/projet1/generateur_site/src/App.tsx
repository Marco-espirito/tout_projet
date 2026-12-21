import { useState, useRef } from "react";
import Editor, { type EditorHandle } from "./Editor";

function cleanHtml(raw: string): string {
  let html = raw
    .replace(/^```html\s*/i, "")
    .replace(/^```\s*/i, "")
    .replace(/```\s*$/i, "")
    .trim();

  const doctypeIndex = html.search(/<!DOCTYPE/i);
  if (doctypeIndex > 0) {
    html = html.slice(doctypeIndex);
  } else {
    const htmlIndex = html.search(/<html/i);
    if (htmlIndex > 0) html = html.slice(htmlIndex);
  }

  html = html.replace(/<\s+(id=|class=)/gi, "<div $1");
  html = html.replace(/<html="([^"]*)"/gi, '<html lang="$1"');
  html = html.replace(/<?script[^>]*tailwindcss[^>]*>(<\/script>)?/gi, "");

  if (!html.includes("cdn.tailwindcss.com")) {
    html = html.replace(
      /<\/head>/i,
      '<script src="https://cdn.tailwindcss.com"></script></head>'
    );
  }

  html = html.replace(/<head\s+</gi, "<head><");
  return html.trim();
}

function App() {
  const [prompt, setPrompt] = useState("");
  const [html, setHtml] = useState("");
  const [loading, setLoading] = useState(false);
  const [instruction, setInstruction] = useState("");
  const [modifying, setModifying] = useState(false);
  const [selectedInfo, setSelectedInfo] = useState<{ tagName: string; id: string } | null>(null);
  const editorRef = useRef<EditorHandle>(null);

  const handleGenerate = async () => {
    if (!prompt.trim()) return;
    setLoading(true);
    setHtml("");

    try {
      const res = await fetch("http://localhost:3001/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt }),
      });

      if (!res.body) throw new Error("Pas de flux reçu");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let accumulated = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        accumulated += decoder.decode(value, { stream: true });
        setHtml(accumulated);
      }

      setHtml(cleanHtml(accumulated));
    } catch (err) {
      console.error(err);
      alert("Erreur lors de la génération");
    } finally {
      setLoading(false);
    }
  };

  const handleStyleElement = async () => {
    if (!instruction.trim()) return;
    const elementHtml = editorRef.current?.getSelectedHtml();
    if (!elementHtml) {
      alert("Clique d'abord sur un élément du site à modifier");
      return;
    }

    setModifying(true);
    try {
      const res = await fetch("http://localhost:3001/style-element", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ elementHtml, instruction }),
      });
      const data = await res.json();
      if (data.error) throw new Error(data.error);

      // On applique du CSS inline — fonctionne sans dépendre de Tailwind
      editorRef.current?.applyStylesToSelected(data.styles || {});
      setInstruction("");
    } catch (err) {
      console.error(err);
      alert("Erreur lors de la modification du style");
    } finally {
      setModifying(false);
    }
  };

  return (
    <div style={{ display: "flex", height: "100vh", fontFamily: "sans-serif" }}>
      <div style={{ width: "280px", padding: "20px", borderRight: "1px solid #ddd", display: "flex", flexDirection: "column", gap: "12px" }}>
        <h2>🪄 Générateur IA</h2>
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Décris le site que tu veux..."
          style={{ height: "150px", padding: "10px", fontSize: "14px", borderRadius: "8px", border: "1px solid #ccc", resize: "none" }}
        />
        <button
          onClick={handleGenerate}
          disabled={loading}
          style={{ padding: "12px", fontSize: "16px", background: loading ? "#999" : "#6366f1", color: "white", border: "none", borderRadius: "8px", cursor: "pointer" }}
        >
          {loading ? "Génération..." : "Générer le site"}
        </button>

        {html && (
          <div style={{ marginTop: "20px", borderTop: "1px solid #444", paddingTop: "20px", display: "flex", flexDirection: "column", gap: "12px" }}>
            <h3 style={{ color: "#fff", margin: 0, fontSize: "16px" }}>💬 Modifier avec l'IA</h3>

            <div style={{ padding: "8px 12px", background: selectedInfo ? "#1e3a8a" : "#374151", borderRadius: "8px", fontSize: "13px", color: "#fff" }}>
              {selectedInfo
                ? `✅ Sélectionné : <${selectedInfo.tagName}>${selectedInfo.id ? ` #${selectedInfo.id}` : ""}`
                : "👆 Clique sur un élément du site pour le modifier"}
            </div>

            <textarea
              value={instruction}
              onChange={(e) => setInstruction(e.target.value)}
              placeholder="Ex : mets le texte en rouge, centre le titre, fond bleu..."
              style={{ height: "80px", padding: "10px", fontSize: "14px", borderRadius: "8px", border: "1px solid #ccc", resize: "none" }}
            />
            <button
              onClick={handleStyleElement}
              disabled={modifying || !selectedInfo}
              style={{ padding: "12px", fontSize: "16px", background: (modifying || !selectedInfo) ? "#999" : "#10b981", color: "white", border: "none", borderRadius: "8px", cursor: "pointer" }}
            >
              {modifying ? "Modification..." : "Modifier l'élément sélectionné"}
            </button>
          </div>
        )}
      </div>

      <div style={{ flex: 1, background: "#f9f9f9" }}>
        {html ? (
          <Editor html={html} ref={editorRef} onSelect={setSelectedInfo} />
        ) : (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", color: "#999" }}>
            Le site généré apparaîtra ici, éditable
          </div>
        )}
      </div>
    </div>
  );
}

export default App;