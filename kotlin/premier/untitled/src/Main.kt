class Voiture {
    var marque: String
    var modele : String
    var annee: Int

    constructor(marque: String, modele: String, annee: Int) {
        this.marque = marque
        this.modele = modele
        this.annee = annee
    }
    fun Changer_Marque(nouvelle_marque: String) {
        marque = nouvelle_marque
    }
    fun changer_modele(nouvelle_modele: String) {
        modele = nouvelle_modele
    }
    fun affichage (){
        println("Marque: $marque")
        println("Modele: $modele")
    }

}
fun main(){
    var voiture = Voiture("BMW","serie 6",2025)
    voiture.affichage()
    print("modification")
    voiture.changer_modele("Serie 6")
    voiture.affichage()

}