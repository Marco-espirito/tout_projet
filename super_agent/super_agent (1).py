import os
from typing import List, Optional
from pydantic import BaseModel, Field

# Composants LangChain / Google
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate

# Composants Agent / Outils
from langgraph.prebuilt import create_react_agent
from langchain_core.tools import tool
from langchain_community.tools import DuckDuckGoSearchRun

# ==========================================
# 1. SCHÉMAS DE DONNÉES (L'Extracteur JSON)
# ==========================================
class Article(BaseModel):
    nom: str = Field(description="Le nom exact du produit, ex: 'bacon', 'cheddar'")
    quantite: float = Field(description="La quantité numérique, ex: 150, 2, 0.5")
    unite: Optional[str] = Field(description="L'unité de mesure (g, kg, cl, litre, tranche, pièce). Null si non précisé.")
    rayon: str = Field(description="Le rayon estimé du supermarché (ex: Fruits et Légumes, Boucherie, Frais)")

class ListeDeCourses(BaseModel):
    articles: List[Article] = Field(description="La liste complète des articles à acheter")


# ==========================================
# 2. OUTIL DE RECHERCHE WEB
# ==========================================
search = DuckDuckGoSearchRun()

@tool
def chercher_recette_web(requete: str) -> str:
    """Outil pour chercher de vraies recettes, ingrédients et temps de préparation sur internet."""
    print(f"   [🌐 RECHERCHE EN COURS] {requete}...")
    return search.invoke(requete)


# ==========================================
# 3. INITIALISATION DES MOTEURS IA
# ==========================================
# On utilise Gemini 3.6 Flash pour tout le processus
llm = ChatGoogleGenerativeAI(model="gemini-3.6-flash", temperature=0.1)

# A. Le Cerveau Agentique (Recherche)
agent_recherche = create_react_agent(llm, tools=[chercher_recette_web])

# B. Le Cerveau Extracteur (Formatage)
extracteur_json = llm.with_structured_output(ListeDeCourses)
prompt_extraction = PromptTemplate.from_template(
    """Tu es un assistant spécialisé dans l'optimisation des courses. 
    Analyse la recette suivante et extrais CHAQUE ingrédient pour le formater strictement selon le schéma demandé.
    
    Recette à analyser :
    {texte_brut}
    """
)
chaine_extraction = prompt_extraction | extracteur_json


# ==========================================
# 4. LE FLUX PRINCIPAL (Le Workflow)
# ==========================================
if __name__ == "__main__":
    
    # La demande de base
    requete_initiale = "Trouve une recette de fajitas au bœuf très gourmande pour deux ados de 10 et 13 ans. Donne les ingrédients précis et les étapes."
    
    print("\n" + "="*60)
    print("🚀 ÉTAPE 1 : L'agent cherche et valide la recette idéale...")
    print("="*60)
    
    # Exécution de la recherche
    resultat_recherche = agent_recherche.invoke({"messages": [("user", requete_initiale)]})
    
    # Nettoyage du texte généré par l'agent
    contenu = resultat_recherche["messages"][-1].content
    recette_brute = contenu[0]["text"] if isinstance(contenu, list) else contenu
    
    print("\n🍽️ LA RECETTE RETENUE PAR L'IA :")
    print("-" * 60)
    print(recette_brute)
    print("-" * 60)
    
    print("\n\n" + "="*60)
    print("🧠 ÉTAPE 2 : Traduction en liste de courses structurée...")
    print("="*60)
    
    # Exécution de l'extraction sur la recette fraîchement trouvée
    resultat_courses = chaine_extraction.invoke({"texte_brut": recette_brute})
    
    print("\n🛒 LISTE DE COURSES PRÊTE POUR L'AUTOMATISATION :")
    for article in resultat_courses.articles:
        unite_str = f" {article.unite}" if article.unite else " pièce(s)"
        print(f" ▫️ {article.quantite}{unite_str} de {article.nom} (Rayon: {article.rayon})")
        
    print("\n✅ Flux terminé avec succès !")