class voiture{
    var marque : String
    var modele : String
    var annee : Int

    constructor(marque : String , modele : String, annee : Int){
        this.marque = marque
        this.modele = modele
        this.annee = annee
    }
    fun changer_marque(nouvelle_marque : String){
        marque = nouvelle_marque
    }
    fun changer_modele(nouvelle_modele : String){
        modele = nouvelle_modele
    }
    fun affichage(){
        println("marque : $marque")
        println("modele: $modele")
        println("annee: $annee")
    }
}
fun main (){
    var voiture1 = voiture("BMw","SErie 6",2016)
    voiture1.affichage()
    println("apres modification")
    voiture1.changer_marque("citoyenne")
    voiture1.affichage()
}