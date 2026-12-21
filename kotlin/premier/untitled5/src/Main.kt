open class Vehicule(
    val marque: String,
    val annee: Int,
    val couleur: String
) {

    open fun afficherDetails() {
        println("Marque : $marque")
        println("Année : $annee")
        println("Couleur : $couleur")
    }

    open fun klaxonner() {
        println("Le véhicule klaxonne")
    }
}


// Classe Voiture
class Voiture(
    marque: String,
    annee: Int,
    couleur: String,
    val nombrePortes: Int
) : Vehicule(marque, annee, couleur) {

    override fun afficherDetails() {
        super.afficherDetails()
        println("Nombre de portes : $nombrePortes")
    }

    override fun klaxonner() {
        println("La voiture fait : Bip Bip !")
    }
}


// Classe Camion
class Camion(
    marque: String,
    annee: Int,
    couleur: String,
    val capaciteChargement: Double
) : Vehicule(marque, annee, couleur) {

    override fun afficherDetails() {
        super.afficherDetails()
        println("Capacité de chargement : $capaciteChargement tonnes")
    }

    override fun klaxonner() {
        println("Le camion fait : Pouet Pouet !")
    }
}


// Classe Moto
class Moto(
    marque: String,
    annee: Int,
    couleur: String,
    val sidecar: Boolean
) : Vehicule(marque, annee, couleur) {

    override fun afficherDetails() {
        super.afficherDetails()

        if (sidecar) {
            println("Présence de sidecar : Oui")
        } else {
            println("Présence de sidecar : Non")
        }
    }

    override fun klaxonner() {
        println("La moto fait : Bip !")
    }
}


// Classe Garage
class Garage {

    private val vehicules = mutableListOf<Vehicule>()

    fun ajouterVehicule(vehicule: Vehicule) {
        vehicules.add(vehicule)
        println("${vehicule.marque} ajouté au garage.")
    }

    fun afficherGarage() {

        println("\n===== GARAGE =====")

        for (vehicule in vehicules) {

            vehicule.afficherDetails()
            vehicule.klaxonner()

            println("----------------------")
        }
    }
}


// Programme principal
fun main() {

    val garage = Garage()

    val voiture1 = Voiture(
        "BMW",
        2020,
        "Noir",
        5
    )

    val voiture2 = Voiture(
        "Mercedes",
        2022,
        "Gris",
        3
    )

    val camion1 = Camion(
        "Volvo",
        2018,
        "Blanc",
        15.5
    )

    val moto1 = Moto(
        "Yamaha",
        2024,
        "Bleu",
        false
    )

    val moto2 = Moto(
        "Honda",
        2021,
        "Rouge",
        true
    )

    garage.ajouterVehicule(voiture1)
    garage.ajouterVehicule(voiture2)
    garage.ajouterVehicule(camion1)
    garage.ajouterVehicule(moto1)
    garage.ajouterVehicule(moto2)

    garage.afficherGarage()
}