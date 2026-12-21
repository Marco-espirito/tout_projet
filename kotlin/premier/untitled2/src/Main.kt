class voiture{
    var marque : String
        private set
    var modele : String
        private set
    var annee : Int
        private set

    constructor(marque : String , modele : String, annee : Int){
        this.marque = marque
        this.modele = modele
        this.annee = annee

        nombreVoiture ++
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
    companion object{
        var nombreVoiture : Int = 0
        private set

        fun affichage_nb_voiture(){
            println("Nombre Voiture : $nombreVoiture")
        }
    }
}
fun main (){
    var voiture1 = voiture("BMw","SErie 6",2016)
    voiture1.affichage()
    println("apres modification")
    voiture1.changer_marque("peugeot")
    voiture1.affichage()

    voiture.affichage_nb_voiture()
}
