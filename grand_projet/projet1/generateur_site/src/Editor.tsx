import { useEffect, useRef, useImperativeHandle, forwardRef } from "react";
import grapesjs from "grapesjs";
import "grapesjs/dist/css/grapes.min.css";
import "./editor-overrides.css";
import presetWebpage from "grapesjs-preset-webpage";

interface EditorProps {
  html: string;
  onSelect?: (info: { tagName: string; id: string } | null) => void;
}

export interface EditorHandle {
  getCurrentHtml: () => string;
  getSelectedHtml: () => string | null;
  replaceSelectedHtml: (newHtml: string) => void;
  applyStylesToSelected: (styles: Record<string, string>) => void;
}

const Editor = forwardRef<EditorHandle, EditorProps>(({ html, onSelect }, ref) => {
  const editorRef = useRef<ReturnType<typeof grapesjs.init> | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useImperativeHandle(ref, () => ({
    getCurrentHtml: () => {
      if (!editorRef.current) return "";
      const bodyHtml = editorRef.current.getHtml();
      const css = editorRef.current.getCss();
      const cleanBody = bodyHtml
        .replace(/<\/?html[^>]*>/gi, "")
        .replace(/<\/?head[^>]*>/gi, "")
        .replace(/<\/?body[^>]*>/gi, "")
        .replace(/<meta[^>]*>/gi, "")
        .replace(/<title[^>]*>.*?<\/title>/gi, "")
        .replace(/<!DOCTYPE[^>]*>/gi, "")
        .trim();
      return `<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<script src="https://cdn.tailwindcss.com"></script>
<style>${css}</style>
</head>
<body>
${cleanBody}
</body>
</html>`;
    },

    getSelectedHtml: () => {
      if (!editorRef.current) return null;
      const selected = editorRef.current.getSelected();
      if (!selected) return null;
      return selected.toHTML();
    },

    replaceSelectedHtml: (newHtml: string) => {
      if (!editorRef.current) return;
      const selected = editorRef.current.getSelected();
      if (!selected) return;
      selected.replaceWith(newHtml);
    },

    // Applique du CSS inline sur l'élément sélectionné (indépendant de Tailwind)
    applyStylesToSelected: (styles: Record<string, string>) => {
      if (!editorRef.current) return;
      const selected = editorRef.current.getSelected();
      if (!selected) return;
      selected.addStyle(styles);
    },
  }));

  useEffect(() => {
    if (!containerRef.current || editorRef.current) return;

    const editor = grapesjs.init({
      container: containerRef.current,
      height: "100%",
      width: "100%",
      storageManager: false,
      plugins: [presetWebpage],
      pluginsOpts: {
        [presetWebpage as never]: {},
      },
    });

    editorRef.current = editor;

    editor.on("component:selected", (component) => {
      if (!onSelect) return;
      const tagName = component.get("tagName") || "élément";
      const id = component.getId?.() || "";
      onSelect({ tagName, id });
    });

    editor.on("component:deselected", () => {
      onSelect?.(null);
    });

    return () => {
      editor.destroy();
      editorRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (editorRef.current && html) {
      const editor = editorRef.current;
      editor.DomComponents.clear();
      editor.setComponents(html);
      editor.refresh();
    }
  }, [html]);

  return <div ref={containerRef} style={{ height: "100%" }} />;
});

Editor.displayName = "Editor";

export default Editor;