open class Vehicule {
    // Classe principale contenant les caractéristiques communes à tous les vehicules

    var marque: String
    var annee_fabrication: Int
    var couleur: String

    constructor(
        marque: String,
        annee_fabrication: Int,
        couleur: String
    ) {
        this.marque = marque
        this.annee_fabrication = annee_fabrication
        this.couleur = couleur
    }

    // utilisation de open pour l'heritage

    open fun afficher_detail() {
        println("Marque : $marque")
        println("Année : $annee_fabrication")
        println("Couleur : $couleur")
    }

    open fun klaxonner() {
        println("Bruit de klaxon")
    }
}

// Voiture hérite de Vehicule
class Voiture(
    marque: String,
    annee_fabrication: Int,
    couleur: String,
    var nombre_porte: Int
) : Vehicule(marque, annee_fabrication, couleur) {

    // override permet de redéfinir une méthode héritée de la classe Vehicule

    override fun afficher_detail() {
        super.afficher_detail()
        println("Nombre de portes : $nombre_porte")
    }

    override fun klaxonner() {
        println("Poum poummmmmmm")
    }
}
// camion herite de Vehicule et on ajoute la capacité de chargement
class Camion(
    marque: String,
    annee_fabrication: Int,
    couleur: String,
    val capaciteChargement: Double
) : Vehicule(marque, annee_fabrication, couleur) {


    override fun afficher_detail() {
        super.afficher_detail()
        println("Capacité de chargement : $capaciteChargement")
    }

    override fun klaxonner() {
        println("Pinnnnnnnnnn")
    }
}
// Moto hérite de Vehicule et elle possede un attribut permettant de savoir si elle a une sidecar
class Moto(
    marque: String,
    annee_fabrication: Int,
    couleur: String,
    var sideCar: Boolean
) : Vehicule(marque, annee_fabrication, couleur) {


    override fun afficher_detail() {

        // super permet d'appeler d'abord la méthode de la classe mère Vehicule.

        super.afficher_detail()
            if (sideCar) {
                println("Présence de sidecar : Oui")
            } else {
                println("Présence de sidecar : Non")
            }
    }
    override fun klaxonner() {
        println("Kikiiiiiiiiii")
    }
}
// garage contient une collection de vehicule
class Garage {

    // le polymorphisme permet de stocker différents types de vehicule une même liste de type Vehicule

    private val vehicules = mutableListOf<Vehicule>()

    // ajout d'un véhicule dans le garage

    fun ajouterVehicule(vehicule: Vehicule) {
        vehicules.add(vehicule)
        println("${vehicule.marque} ajouté au garage.")
    }

    // parcourt de tous les vehicules du garage

    fun afficherGarage() {
        for (vehicule in vehicules) {
            vehicule.afficher_detail()
            vehicule.klaxonner()
            if (vehicule is Voiture) {     // is permet de vérifier le type réel d'un véhicule
                println("Ce véhicule est une voiture")
                println("    ")
            } else if (vehicule is Camion) {
                println("Ce véhicule est un camion")
                println("    ")
            } else if (vehicule is Moto) {
                println("Ce véhicule est une moto")
                println("    ")
            }
        }

    }
}
fun main() {

    val garage = Garage()

    val voiture1 = Voiture(
        "porshe",
        2020,
        "noir",
        5
    )

    val voiture2 = Voiture(
        "aston martin",
        2022,
        "gris",
        3
    )

    val camion1 = Camion(
        "mercedes",
        2018,
        "blanc",
        15.5
    )

    val moto1 = Moto(
        "honda",
        2024,
        "bleu",
        false
    )

    val moto2 = Moto(
        "ktm",
        2021,
        "rouge",
        true
    )

    garage.ajouterVehicule(voiture1)
    garage.ajouterVehicule(voiture2)
    garage.ajouterVehicule(camion1)
    garage.ajouterVehicule(moto1)
    garage.ajouterVehicule(moto2)
    println("    ")
    garage.afficherGarage()
}