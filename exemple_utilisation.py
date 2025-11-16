#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Exemple d'utilisation du programme Banc Solinov
"""

import time
from banc_solinov import BancSolinov


def exemple_debug():
    """Exemple en mode Debug (simulation)"""
    print("="*60)
    print("EXEMPLE EN MODE DEBUG (SIMULATION)")
    print("="*60)

    # Créer une instance en mode Debug
    banc = BancSolinov(mode='Debug')

    # Configurer l'essai
    frequences = [20, 25, 30, 35, 40]  # Hz
    temps_entre_freq = 10  # 10 secondes entre chaque fréquence (pour test rapide)

    # Consigne de température
    banc.consigne_temperature = 80.0  # °C

    print(f"\nConfiguration de l'essai:")
    print(f"  - Fréquences: {frequences} Hz")
    print(f"  - Temps entre fréquences: {temps_entre_freq} s")
    print(f"  - Consigne température: {banc.consigne_temperature}°C")
    print(f"  - Fichier de sortie: exemple_debug.csv")

    # Démarrer l'acquisition
    banc.demarrer(
        frequences=frequences,
        temps_entre_freq=temps_entre_freq,
        nom_fichier='exemple_debug.csv',
        enregistrer=True
    )

    # Laisser tourner pendant 60 secondes
    print("\nAcquisition en cours (60 secondes)...")
    print("Appuyez sur Ctrl+C pour arrêter plus tôt\n")

    try:
        temps_max = 60
        temps_debut = time.time()

        while banc.running and (time.time() - temps_debut) < temps_max:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nArrêt demandé par l'utilisateur")

    # Arrêter proprement
    banc.arreter()

    print("\n" + "="*60)
    print("Essai terminé. Données enregistrées dans 'exemple_debug.csv'")
    print("="*60)


def exemple_reel():
    """Exemple en mode Run (matériel réel)"""
    print("="*60)
    print("EXEMPLE EN MODE RUN (MATÉRIEL RÉEL)")
    print("="*60)
    print("\nATTENTION: Ce mode nécessite le matériel Solinov connecté!")
    print("Assurez-vous que:")
    print("  - Le variateur est sous tension")
    print("  - Les centrales SA32 sont en mode Run")
    print("  - Le débitmètre FC051 est allumé")
    print("  - L'alimentation IT69 est configurée")
    print("="*60)

    reponse = input("\nContinuer? (o/N): ")
    if reponse.lower() != 'o':
        print("Annulé.")
        return

    # Créer une instance en mode Run
    banc = BancSolinov(mode='Run')

    # Configuration de l'essai réel
    frequences = [20, 30, 40, 50]  # Hz
    temps_entre_freq = 300  # 5 minutes entre chaque fréquence

    # Consigne de température
    banc.consigne_temperature = 100.0  # °C

    print(f"\nConfiguration de l'essai:")
    print(f"  - Fréquences: {frequences} Hz")
    print(f"  - Temps entre fréquences: {temps_entre_freq} s ({temps_entre_freq/60:.1f} min)")
    print(f"  - Consigne température: {banc.consigne_temperature}°C")
    print(f"  - Fichier de sortie: essai_solinov.csv")

    # Démarrer l'acquisition
    if not banc.demarrer(
        frequences=frequences,
        temps_entre_freq=temps_entre_freq,
        nom_fichier='essai_solinov.csv',
        enregistrer=True
    ):
        print("Erreur lors du démarrage!")
        return

    print("\nAcquisition en cours...")
    print("Appuyez sur Ctrl+C pour arrêter\n")

    try:
        while banc.running:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nArrêt demandé par l'utilisateur")

    # Arrêter proprement
    banc.arreter()

    print("\n" + "="*60)
    print("Essai terminé. Données enregistrées dans 'essai_solinov.csv'")
    print("="*60)


def exemple_simple():
    """Exemple le plus simple possible"""
    from banc_solinov import BancSolinov

    # Mode Debug pour simulation
    banc = BancSolinov(mode='Debug')

    # Démarrer avec paramètres par défaut
    banc.demarrer(
        frequences=[30],  # Une seule fréquence
        temps_entre_freq=60,
        nom_fichier='simple.csv',
        enregistrer=True
    )

    # Attendre 30 secondes
    time.sleep(30)

    # Arrêter
    banc.arreter()


if __name__ == '__main__':
    print("\nExemples d'utilisation du Banc Solinov\n")
    print("1. Mode Debug (simulation)")
    print("2. Mode Run (matériel réel)")
    print("3. Exemple simple")
    print("0. Quitter")

    choix = input("\nVotre choix: ")

    if choix == '1':
        exemple_debug()
    elif choix == '2':
        exemple_reel()
    elif choix == '3':
        exemple_simple()
    else:
        print("Au revoir!")
