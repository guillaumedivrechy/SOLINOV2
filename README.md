# Banc Solinov - Programme Python

Ce programme Python reproduit exactement les fonctionnalités du programme LabVIEW pour le contrôle et l'acquisition de données du banc d'essai Solinov.

## Description

Le banc Solinov est un système expérimental composé de :
- Une veine d'essai équipée de capteurs de température (Pt100) et de pression
- Un variateur de vitesse contrôlant une soufflerie
- Plusieurs instruments de mesure communicant via Modbus (TCP/IP et série)
- Un système d'acquisition et de contrôle

## Fonctionnalités

Le programme assure les fonctions suivantes :

### Acquisition de données
- **SA32 (1&2)** : Centrales d'acquisition des températures
- **PC10** : Mesures de température et tensions
- **WEST8010+** : Mesures de Ts2 et pression statique Ps
- **WEST8010** : Contrôle de température avec consigne
- **FC051** : Débitmètre pour mesure différentielle de pression
- **FC012** : Mesure de différence de pression dans la veine
- **IT69** : Mesure de voltage et courant de l'alimentation

### Contrôle
- Pilotage du variateur de vitesse (fréquences programmables)
- Régulation de température via consigne programmable
- Gestion de séquences d'essais avec changements de fréquence automatiques

### Calculs thermodynamiques
- Propriétés thermophysiques de l'air (ρ, Cp, μ, λ) en fonction de la température
- Débit massique à partir de ΔP, P et T
- Puissance récupérée sur l'air : `P_air = ṁ × Cp × ΔT`
- Puissance de conduction à travers les parois : `P_cond = λ × A × ΔT / e`
- Puissance électrique : `P_elec = U × I`
- Bilan thermique avec calcul des pertes

### Traitement du signal
- Filtrage IIR passe-bas pour stabilisation des mesures
- Moyennes glissantes
- Détection de stabilisation

### Enregistrement
- Export des données en fichier CSV avec horodatage
- Colonnes : temps, débit, fréquence, pression, températures, puissances, bilans énergétiques

## Installation

### Prérequis
- Python 3.8 ou supérieur
- pip (gestionnaire de paquets Python)

### Dépendances

Installer les dépendances avec :

```bash
pip install -r requirements.txt
```

Les bibliothèques nécessaires sont :
- **numpy** : Calculs numériques
- **pymodbus** : Communication Modbus TCP/IP et série
- **pyserial** : Communication série (débitmètre FC051)
- **matplotlib** : Visualisation (optionnel, pour extension future)

## Configuration

### Mode de fonctionnement

Le programme peut fonctionner en deux modes :

1. **Mode 'Run'** : Communication réelle avec les instruments
   ```python
   banc = BancSolinov(mode='Run')
   ```

2. **Mode 'Debug'** : Simulation avec génération de données aléatoires
   ```python
   banc = BancSolinov(mode='Debug')
   ```

### Configuration réseau

Les paramètres réseau sont définis dans la classe `BancSolinov` :

```python
self.tcp_address = '192.168.0.7'  # Adresse IP du convertisseur Ethernet
self.rs232_port = 23               # Port RS232
self.rs485_port = 26               # Port RS485
```

### Instruments Modbus

| Instrument | Mesure | Transmission | Protocol | Adresse |
|------------|--------|--------------|----------|---------|
| WEST8010+ | Ts2 | ETH/RS485 | ModBus | Slave 4 |
| WEST8010+ | Ps | ETH/RS485 | ModBus | Slave 3 |
| WEST8010 | Tc | ETH/RS485 | ModBus | Slave 5 |
| SA32 (1) | T | RS232 | ModBus | COM3 |
| SA32 (2) | T | ETH/RS232 | ModBus | Slave 1 |
| PC10 | T et V | RS232 | ModBus | COM1 |
| FC051 | DP51 | RS232 | ASCII | COM4 |
| Variateur | Freq | ETH/RS485 | ModBus | Slave 1 |

## Utilisation

### Exemple basique

```python
from banc_solinov import BancSolinov

# Créer une instance en mode Debug (simulation)
banc = BancSolinov(mode='Debug')

# Définir les fréquences à tester
frequences = [20, 25, 30, 35, 40, 45, 50]  # Hz

# Démarrer l'acquisition
banc.demarrer(
    frequences=frequences,
    temps_entre_freq=120,  # 2 minutes entre chaque changement
    nom_fichier='essai_solinov.csv',
    enregistrer=True
)

# L'acquisition tourne en arrière-plan
# Appuyer sur Ctrl+C pour arrêter
```

### Exemple avec mode réel

```python
from banc_solinov import BancSolinov

# Créer une instance en mode réel
banc = BancSolinov(mode='Run')

# Configuration de l'essai
banc.consigne_temperature = 100.0  # °C

# Démarrer
banc.demarrer(
    frequences=[30, 40, 50],
    temps_entre_freq=180,  # 3 minutes
    nom_fichier='essai_100C.csv',
    enregistrer=True
)

# Attendre la fin ou arrêter manuellement
try:
    while banc.running:
        time.sleep(1)
except KeyboardInterrupt:
    banc.arreter()
```

### Script principal

Le fichier `banc_solinov.py` contient une fonction `main()` qui peut être exécutée directement :

```bash
python banc_solinov.py
```

## Structure du programme

### Classe principale : `BancSolinov`

#### Méthodes d'initialisation
- `__init__(mode)` : Initialise le banc
- `initialiser_communications()` : Configure les clients Modbus et série
- `initialiser_fichier_enregistrement(nom)` : Crée le fichier CSV

#### Méthodes d'acquisition
- `lire_sa32_1()` : Lit températures SA32_1
- `lire_sa32_2()` : Lit températures SA32_2
- `lire_pc10()` : Lit PC10 (températures et tensions)
- `lire_temperature_sortie_debitmetre()` : Lit Ts2
- `lire_pression_statique()` : Lit Ps
- `lire_donnees_debitmetre()` : Lit débitmètre FC051
- `lire_voltage_courant()` : Lit alimentation IT69

#### Méthodes de contrôle
- `regler_frequence_variateur(freq)` : Change la fréquence du variateur
- `imposer_consigne_temperature(temp)` : Impose la consigne de température
- `lire_temperature_mesuree_resistances()` : Lit température mesurée
- `lire_etat_alarme()` : Vérifie l'état ON/OFF

#### Méthodes de calcul
- `calculer_debit_massique(dp, p, t)` : Calcule le débit
- `calculer_puissance_air(debit, te, ts)` : Calcule P_air
- `calculer_puissance_conduction(t_sup, t_inf)` : Calcule P_cond
- `calculer_puissance_electrique(v, i)` : Calcule P_elec

#### Méthodes de traitement
- `filtrer_signal(signal, freq_ss, n)` : Filtre IIR
- `verifier_stabilisation(data, tol)` : Vérifie stabilité

#### Méthodes principales
- `boucle_acquisition()` : Boucle principale d'acquisition
- `demarrer(...)` : Démarre l'acquisition
- `arreter()` : Arrête proprement

## Format du fichier de sortie

Le fichier CSV contient les colonnes suivantes :

```
temps_ecoule(s); debit(kg/s); freq(hz)_actuelle; pression(pas); Ts2;
Ti1; Ti2; Ti3; Ti4; Ti5; To1; To2; To3; To4; To5;
T1; T2; T3; T4; T5; voltage; courant;
P_elec(W); P_conduction(W); P_air(W);
%_cond; %_air; %_pertes
```

## Corrélations thermophysiques de l'air

Les propriétés de l'air sont calculées par des polynômes en fonction de T (K) :

- **Masse volumique** : `ρ = 1.030.5 - 0.19975×T + 3.9734×T²×10⁻⁴`
- **Chaleur spécifique** : `Cp = 1051.99×T + 344.84×T²`
- **Viscosité dynamique** : `μ = 2.334×10⁻³ × T^1.5 / (T + 164.54)`
- **Conductivité thermique** : `λ = 1.458×10⁻⁶ × T^1.5 / (T + 110.4)`

## Dimensions de la veine

- **Hauteur** : 0.03 m
- **Largeur** : 0.1542 m
- **Longueur** : 0.67 m
- **Conductivité alu** : 0.13 W/(m·K)
- **Épaisseur alu** : 0.027 m

## Dépannage

### Problème de connexion Modbus

Vérifier :
- L'adresse IP du convertisseur Ethernet (192.168.0.7)
- Les numéros de ports COM
- Les adresses Slave des instruments

### Erreurs de lecture

Le programme gère les erreurs de communication et continue l'acquisition. Les erreurs sont affichées dans la console.

### Mode Debug

Pour tester le programme sans matériel, utiliser le mode 'Debug' qui simule les mesures.

## Correspondance LabVIEW → Python

| VI LabVIEW | Fonction Python |
|------------|-----------------|
| pression_debit.vi | `calculer_debit_massique()` |
| stabilisation.vi | `filtrer_signal()` |
| sa32.vi | `lire_sa32_1()`, `lire_sa32_2()` |
| Modbus Read/Write | pymodbus |
| IIR Filter | Implémentation manuelle |
| Write to File | csv.writer |

## Auteur

Programme développé à partir de la documentation du Banc Solinov LabVIEW (Novembre 2025).

## Licence

Ce programme est fourni tel quel pour l'utilisation avec le Banc Solinov.
