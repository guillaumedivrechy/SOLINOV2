#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Banc Solinov - Programme d'acquisition et de contrôle
Reproduction du programme LabVIEW en Python
Novembre 2025
"""

import time
import numpy as np
from datetime import datetime
from collections import deque
import serial
from pymodbus.client import ModbusTcpClient, ModbusSerialClient
from pymodbus.constants import Endian
from pymodbus.payload import BinaryPayloadDecoder
import csv
import threading
from pathlib import Path


class BancSolinov:
    """Classe principale pour le contrôle du banc Solinov"""

    def __init__(self, mode='Run'):
        """
        Initialisation du banc Solinov

        Args:
            mode: 'Run' pour communication réelle, 'Debug' pour simulation
        """
        self.mode = mode
        self.stop = False
        self.running = False

        # Configuration réseau et ports série
        self.tcp_address = '192.168.0.7'
        self.rs232_port = 23
        self.rs485_port = 26

        # Clients Modbus
        self.modbus_clients = {}

        # Configuration des voies SA32_1 (acquisition températures)
        self.voies_sa32_1 = ['T1', 'T2', 'T3', 'T4', 'T5', 'To1', 'To2', 'To3']

        # Configuration des voies SA32_2 (acquisition températures)
        self.voies_sa32_2 = ['To1', 'To2', 'To3', 'To4', 'T1', 'T2']

        # Configuration des voies PC10 (mesures et charges)
        self.voies_pc10 = ['T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12', 'diff_pression']

        # Listes pour les températures
        self.list_temperature_superieur = ['T1', 'T2', 'T3', 'T4', 'T5']
        self.list_temperature_inferieur = ['To1', 'To2', 'To3', 'To4', 'To5']
        self.list_temperature_entree = ['Ti1', 'Ti2', 'Ti3', 'Ti4', 'Ti5']
        self.list_temperature_sortie = ['To1', 'To2', 'To3', 'To4', 'To5']

        # Propriétés de l'air (corrélations thermophysiques)
        # Formules polynomiales en fonction de la température
        self.air_properties = {
            'rho': lambda T: 1.030.5 - 0.19975 * ((T + 273.15) + 3.9734 * ((T + 273.15) ** 2) / 10 ** 4),  # kg/m³
            'cp': lambda T: 1051.99 * ((T + 273.15) + 344.84 * ((T + 273.15) ** 2)),  # J/(kg·K)
            'mu': lambda T: 2.334 * (10 ** (-3)) * ((T + 273.15) ** 1.5) / ((T + 273.15) + 164.54),  # Pa·s
            'lambda': lambda T: 1.458 * (10 ** (-6)) * ((T + 273.15) ** 1.5) / ((T + 273.15) + 110.4)  # W/(m·K)
        }

        # Dimensions de la veine
        self.hauteur = 0.03  # m
        self.largeur = 0.1542  # m
        self.longueur = 0.67  # m
        self.k_alu = 0.13  # W/(m·K)
        self.e_alu = 0.027  # m

        # Paramètres de contrôle
        self.consigne_temperature = 0.0
        self.temperature_mesuree = 0.0
        self.temperature_consigne_actuelle = 0.0
        self.alimentation_on_off = False

        # Fréquences du variateur
        self.frequences = []
        self.frequence_actuelle = 0.0
        self.temps_entre_frequence = 0  # secondes

        # Données mesurées
        self.valeurs_sa32_1 = []
        self.valeurs_sa32_2 = []
        self.valeurs_pc10 = []
        self.erreur_sa32_1 = []
        self.erreur_sa32_2 = []

        # Données du débitmètre et capteurs de pression
        self.debit_massique = 0.0
        self.pression_pas = 0.0
        self.dp_pas = 0.0
        self.ts2 = 0.0

        # Voltages et courants
        self.voltage = 0.0
        self.courant = 0.0

        # Puissances calculées
        self.p_air = 0.0  # Puissance récupérée sur l'air
        self.p_conduction = 0.0  # Puissance de conduction
        self.p_elec = 0.0  # Puissance électrique
        self.pertes_thermiques_percent = 0.0

        # Buffers pour stabilisation
        self.buffer_size = 100
        self.data_buffer = deque(maxlen=self.buffer_size)
        self.derniers_valeurs = 10
        self.frequence_ss = 100.0  # Fréquence de coupure basse pour filtre

        # Fichier d'enregistrement
        self.file_path = None
        self.enregistrer_donnees = False
        self.csv_writer = None
        self.csv_file = None

        # Temps écoulé
        self.temps_ecoule = 0.0
        self.start_time = None

        # Historique pour graphes
        self.historique_temperatures_entree = deque(maxlen=1000)
        self.historique_temperatures_sortie = deque(maxlen=1000)
        self.historique_temperatures_superieur = deque(maxlen=1000)
        self.historique_temperatures_inferieur = deque(maxlen=1000)
        self.historique_vitesse_debit = deque(maxlen=1000)
        self.historique_puissances = deque(maxlen=1000)

        # Thread pour l'acquisition
        self.acquisition_thread = None

    def initialiser_communications(self):
        """Initialise les connexions Modbus et série"""
        if self.mode == 'Debug':
            print("Mode Debug: Communications simulées")
            return True

        try:
            # Client Modbus TCP/IP pour variateur et instruments ETH/RS485
            self.modbus_clients['tcp'] = ModbusTcpClient(
                host=self.tcp_address,
                port=502
            )

            # Client Modbus série pour SA32_1 (COM3)
            self.modbus_clients['sa32_1'] = ModbusSerialClient(
                port='COM3',
                baudrate=9600,
                bytesize=8,
                parity='N',
                stopbits=1,
                timeout=1
            )

            # Client Modbus série pour PC10 (COM1)
            self.modbus_clients['pc10'] = ModbusSerialClient(
                port='COM1',
                baudrate=9600,
                bytesize=8,
                parity='N',
                stopbits=1,
                timeout=1
            )

            # Client série pour débitmètre FC051 (COM4 - protocole ASCII)
            self.serial_fc051 = serial.Serial(
                port='COM4',
                baudrate=9600,
                bytesize=8,
                parity='N',
                stopbits=1,
                timeout=1
            )

            # Connexion aux clients
            for name, client in self.modbus_clients.items():
                if not client.connect():
                    print(f"Erreur de connexion au client {name}")
                    return False

            print("Communications initialisées avec succès")
            return True

        except Exception as e:
            print(f"Erreur lors de l'initialisation des communications: {e}")
            return False

    def initialiser_fichier_enregistrement(self, nom_fichier):
        """
        Initialise le fichier CSV d'enregistrement des données

        Args:
            nom_fichier: Nom du fichier CSV
        """
        self.file_path = Path(nom_fichier)

        try:
            self.csv_file = open(self.file_path, 'w', newline='', encoding='utf-8')
            self.csv_writer = csv.writer(self.csv_file, delimiter=';')

            # En-têtes du fichier
            headers = [
                'temps_ecoule(s)',
                'debit(kg/s)',
                'freq(hz)_actuelle',
                'pression(pas)',
                'Ts2',
                'Ti1', 'Ti2', 'Ti3', 'Ti4', 'Ti5',
                'To1', 'To2', 'To3', 'To4', 'To5',
                'T1', 'T2', 'T3', 'T4', 'T5',
                'voltage', 'courant',
                'P_elec(W)', 'P_conduction(W)', 'P_air(W)',
                '%_cond', '%_air', '%_pertes'
            ]

            self.csv_writer.writerow(headers)
            print(f"Fichier d'enregistrement créé: {self.file_path}")

        except Exception as e:
            print(f"Erreur lors de la création du fichier: {e}")

    def lire_sa32_1(self):
        """Lit les données de la centrale SA32_1 (températures)"""
        if self.mode == 'Debug':
            # Génération de valeurs simulées
            self.valeurs_sa32_1 = [20.0 + np.random.rand() * 5 for _ in self.voies_sa32_1]
            self.erreur_sa32_1 = [0] * len(self.voies_sa32_1)
            return

        try:
            client = self.modbus_clients.get('sa32_1')
            if client:
                # Lecture des registres Modbus pour chaque voie
                values = []
                errors = []

                for i, voie in enumerate(self.voies_sa32_1):
                    # Adresse de base + offset pour chaque voie
                    result = client.read_holding_registers(address=i*2, count=2, slave=1)

                    if not result.isError():
                        decoder = BinaryPayloadDecoder.fromRegisters(
                            result.registers,
                            byteorder=Endian.BIG,
                            wordorder=Endian.BIG
                        )
                        value = decoder.decode_32bit_float()
                        values.append(value)
                        errors.append(0)
                    else:
                        values.append(0.0)
                        errors.append(result.exception_code)

                self.valeurs_sa32_1 = values
                self.erreur_sa32_1 = errors

        except Exception as e:
            print(f"Erreur lecture SA32_1: {e}")
            self.valeurs_sa32_1 = [0.0] * len(self.voies_sa32_1)
            self.erreur_sa32_1 = [1] * len(self.voies_sa32_1)

    def lire_sa32_2(self):
        """Lit les données de la centrale SA32_2 (températures via ETH/RS232)"""
        if self.mode == 'Debug':
            # Génération de valeurs simulées
            self.valeurs_sa32_2 = [20.0 + np.random.rand() * 5 for _ in self.voies_sa32_2]
            self.erreur_sa32_2 = [0] * len(self.voies_sa32_2)
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Lecture via Modbus TCP (Slave 1)
                values = []
                errors = []

                for i, voie in enumerate(self.voies_sa32_2):
                    result = client.read_holding_registers(address=i*2, count=2, slave=1)

                    if not result.isError():
                        decoder = BinaryPayloadDecoder.fromRegisters(
                            result.registers,
                            byteorder=Endian.BIG,
                            wordorder=Endian.BIG
                        )
                        value = decoder.decode_32bit_float()
                        values.append(value)
                        errors.append(0)
                    else:
                        values.append(0.0)
                        errors.append(result.exception_code)

                self.valeurs_sa32_2 = values
                self.erreur_sa32_2 = errors

        except Exception as e:
            print(f"Erreur lecture SA32_2: {e}")
            self.valeurs_sa32_2 = [0.0] * len(self.voies_sa32_2)
            self.erreur_sa32_2 = [1] * len(self.voies_sa32_2)

    def lire_pc10(self):
        """Lit les données de la centrale PC10 (températures et tensions)"""
        if self.mode == 'Debug':
            # Génération de valeurs simulées
            self.valeurs_pc10 = [20.0 + np.random.rand() * 5 for _ in range(len(self.voies_pc10) - 1)]
            self.valeurs_pc10.append(np.random.rand() * 100)  # Différence de pression
            return

        try:
            client = self.modbus_clients.get('pc10')
            if client:
                # Lecture des voies
                values = []

                for i, voie in enumerate(self.voies_pc10):
                    result = client.read_holding_registers(address=i*2, count=2, slave=1)

                    if not result.isError():
                        decoder = BinaryPayloadDecoder.fromRegisters(
                            result.registers,
                            byteorder=Endian.BIG,
                            wordorder=Endian.BIG
                        )
                        value = decoder.decode_32bit_float()
                        values.append(value)
                    else:
                        values.append(0.0)

                self.valeurs_pc10 = values

                # La voie 10 est la différence de pression analogique via PC10
                if len(values) > 9:
                    # Conversion de la tension en pression (formule spécifique au capteur)
                    tension_voie_10 = values[9]
                    # Formule: [-1; 035484*x-0.8701]
                    self.dp_pas = -1.035484 * tension_voie_10 - 0.8701

        except Exception as e:
            print(f"Erreur lecture PC10: {e}")
            self.valeurs_pc10 = [0.0] * len(self.voies_pc10)

    def regler_frequence_variateur(self, frequence):
        """
        Règle la fréquence du variateur de vitesse

        Args:
            frequence: Fréquence en Hz
        """
        if self.mode == 'Debug':
            self.frequence_actuelle = frequence
            print(f"Mode Debug: Fréquence réglée à {frequence} Hz")
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Écriture de la consigne de fréquence (Slave 1 pour variateur)
                # Conversion de la fréquence en valeur registre (dépend du variateur)
                freq_value = int(frequence * 100)  # Exemple: Hz * 100

                result = client.write_register(address=0, value=freq_value, slave=1)

                if not result.isError():
                    self.frequence_actuelle = frequence
                    print(f"Fréquence réglée à {frequence} Hz")
                else:
                    print(f"Erreur lors du réglage de la fréquence: {result}")

        except Exception as e:
            print(f"Erreur réglage fréquence variateur: {e}")

    def imposer_consigne_temperature(self, temperature):
        """
        Impose la consigne de température sur le contrôleur WEST8010

        Args:
            temperature: Température de consigne en °C
        """
        if self.mode == 'Debug':
            self.consigne_temperature = temperature
            print(f"Mode Debug: Consigne température {temperature}°C")
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Écriture de la consigne (Slave 5 pour WEST8010 contrôleur)
                # Conversion de la température en valeur registre
                temp_value = int(temperature * 10)  # Exemple: °C * 10

                result = client.write_register(address=5, value=temp_value, slave=5)

                if not result.isError():
                    self.consigne_temperature = temperature
                    print(f"Consigne température: {temperature}°C")
                else:
                    print(f"Erreur consigne température: {result}")

        except Exception as e:
            print(f"Erreur consigne température: {e}")

    def lire_temperature_mesuree_resistances(self):
        """Lit la température mesurée sur les résistances (WEST8010)"""
        if self.mode == 'Debug':
            self.temperature_mesuree = self.consigne_temperature + np.random.rand() * 2 - 1
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Lecture de la température mesurée (Slave 5, registres 5, 3, 1, 1)
                result = client.read_holding_registers(address=1, count=2, slave=5)

                if not result.isError():
                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers,
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    self.temperature_mesuree = decoder.decode_16bit_int() / 10.0

        except Exception as e:
            print(f"Erreur lecture température mesurée: {e}")

    def lire_temperature_consigne_configuree(self):
        """Lit la température de consigne configurée sur l'appareil"""
        if self.mode == 'Debug':
            self.temperature_consigne_actuelle = self.consigne_temperature
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Lecture de la consigne configurée (Slave 5, registres 5, 3, 7, 1)
                result = client.read_holding_registers(address=7, count=2, slave=5)

                if not result.isError():
                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers,
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    self.temperature_consigne_actuelle = decoder.decode_16bit_int() / 10.0

        except Exception as e:
            print(f"Erreur lecture consigne configurée: {e}")

    def lire_etat_alarme(self):
        """Lit l'état de l'alarme: circuit ouvert (OFF) ou fermé (ON)"""
        if self.mode == 'Debug':
            self.alimentation_on_off = True
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Lecture de l'état (Slave 5, registres 5, 3, 5, 1)
                result = client.read_holding_registers(address=5, count=1, slave=5)

                if not result.isError():
                    self.alimentation_on_off = bool(result.registers[0])

        except Exception as e:
            print(f"Erreur lecture alarme: {e}")

    def lire_temperature_sortie_debitmetre(self):
        """Lit la température Ts2 de sortie du débitmètre (WEST8010+)"""
        if self.mode == 'Debug':
            self.ts2 = 20.0 + np.random.rand() * 5
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Slave 4 pour WEST8010+ mesurant Ts2
                result = client.read_holding_registers(address=1, count=2, slave=4)

                if not result.isError():
                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers,
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    self.ts2 = decoder.decode_16bit_int() / 10.0

        except Exception as e:
            print(f"Erreur lecture Ts2: {e}")

    def lire_pression_statique(self):
        """Lit la pression statique Ps en entrée du débitmètre (WEST8010+)"""
        if self.mode == 'Debug':
            self.pression_pas = 100000 + np.random.rand() * 1000
            return

        try:
            client = self.modbus_clients.get('tcp')
            if client:
                # Slave 3 pour WEST8010+ mesurant Ps
                result = client.read_holding_registers(address=1, count=2, slave=3)

                if not result.isError():
                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers,
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    # Conversion de la valeur affichée en pression absolue
                    pmax_display = result.registers[0]
                    pmin_display = result.registers[1]
                    cmax = 120000
                    cmin = 80000
                    # Formule: P = (Pmax-Pmin)/(Cmax-Cmin) * C + b
                    # avec b = Pmax - a*Cmax
                    a = (pmax_display - pmin_display) / (cmax - cmin)
                    b = pmax_display - a * cmax

                    # Lecture de la valeur courante
                    result2 = client.read_holding_registers(address=9999, count=1, slave=3)
                    if not result2.isError():
                        c_value = result2.registers[0]
                        self.pression_pas = a * c_value + b

        except Exception as e:
            print(f"Erreur lecture pression: {e}")

    def lire_donnees_debitmetre(self):
        """Récupère les données du débitmètre FC051 (protocole ASCII sur RS232)"""
        if self.mode == 'Debug':
            # Simulation du débit
            self.debit_massique = 0.001 + np.random.rand() * 0.0005
            return

        try:
            # Envoi de la commande de lecture (dépend du protocole du FC051)
            self.serial_fc051.write(b'READ\r\n')
            time.sleep(0.1)

            # Lecture de la réponse
            response = self.serial_fc051.readline().decode('ascii').strip()

            # Parsing de la réponse (format spécifique au FC051)
            # Exemple: "DP:xxx.xx T:yy.yy"
            if response:
                parts = response.split()
                for part in parts:
                    if part.startswith('DP:'):
                        self.dp_pas = float(part.split(':')[1])

        except Exception as e:
            print(f"Erreur lecture débitmètre: {e}")

    def calculer_debit_massique(self, dp, p, t):
        """
        Calcule le débit massique à partir de DP, P et T

        Args:
            dp: Différence de pression (Pa)
            p: Pression statique (Pa)
            t: Température (°C)

        Returns:
            Débit massique en kg/s
        """
        # Cette fonction correspond au VI pression_debit.vi
        # Formule de calcul du débit pour élément laminaire

        # Propriétés de l'air à la température T
        rho = self.air_properties['rho'](t)

        # Formule du débit (dépend de la géométrie de l'élément laminaire)
        # Cette formule est spécifique à l'installation
        if dp > 0:
            debit = np.sqrt(2 * dp / rho) * self.hauteur * self.largeur
        else:
            debit = 0.0

        return debit

    def calculer_puissance_air(self, debit, t_entree, ts1):
        """
        Calcule la puissance récupérée sur l'air

        Args:
            debit: Débit massique (kg/s)
            t_entree: Température d'entrée moyenne (°C)
            ts1: Température de sortie (°C)

        Returns:
            Puissance en W
        """
        # Cp de l'air à la température moyenne
        t_moy = (t_entree + ts1) / 2
        cp = self.air_properties['cp'](t_moy)

        # P_air = débit * Cp * (Ts - Te)
        p_air = debit * cp * (ts1 - t_entree)

        return p_air

    def calculer_puissance_conduction(self, t_sup, t_inf):
        """
        Calcule la puissance de conduction à travers les parois

        Args:
            t_sup: Température face supérieure moyenne (°C)
            t_inf: Température face inférieure moyenne (°C)

        Returns:
            Puissance en W
        """
        # P_conduction = lambda * A * (T_sup - T_inf) / épaisseur
        surface = self.longueur * self.largeur
        p_cond = self.k_alu * surface * (t_sup - t_inf) / self.e_alu

        return p_cond

    def calculer_puissance_electrique(self, voltage, courant):
        """
        Calcule la puissance électrique

        Args:
            voltage: Tension (V)
            courant: Courant (A)

        Returns:
            Puissance en W
        """
        return voltage * courant

    def lire_voltage_courant(self):
        """Lit les valeurs de voltage et courant depuis IT69"""
        if self.mode == 'Debug':
            self.voltage = 220 + np.random.rand() * 10
            self.courant = 1.0 + np.random.rand() * 0.5
            return

        try:
            client = self.modbus_clients.get('pc10')
            if client:
                # Lecture des voies de tension et courant
                # Ces valeurs dépendent de la configuration du PC10
                result = client.read_holding_registers(address=0, count=4, slave=1)

                if not result.isError():
                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers[:2],
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    self.voltage = decoder.decode_32bit_float()

                    decoder = BinaryPayloadDecoder.fromRegisters(
                        result.registers[2:],
                        byteorder=Endian.BIG,
                        wordorder=Endian.BIG
                    )
                    self.courant = decoder.decode_32bit_float()

        except Exception as e:
            print(f"Erreur lecture voltage/courant: {e}")

    def filtrer_signal(self, signal, freq_ss, derniers_valeurs):
        """
        Filtre IIR passe-bas et calcule la moyenne des dernières valeurs

        Args:
            signal: Signal d'entrée (tableau)
            freq_ss: Fréquence de coupure (Hz)
            derniers_valeurs: Nombre de dernières valeurs pour la moyenne

        Returns:
            Signal filtré et moyenne
        """
        # Cette fonction correspond au VI stabilisation.vi
        # Implémentation simplifiée d'un filtre IIR

        if len(signal) == 0:
            return [], 0.0

        # Filtre IIR simple (premier ordre)
        alpha = freq_ss / (freq_ss + 1)
        signal_filtre = [signal[0]]

        for i in range(1, len(signal)):
            signal_filtre.append(alpha * signal[i] + (1 - alpha) * signal_filtre[i-1])

        # Moyenne des dernières valeurs
        if len(signal_filtre) >= derniers_valeurs:
            moyenne = np.mean(signal_filtre[-derniers_valeurs:])
        else:
            moyenne = np.mean(signal_filtre)

        return signal_filtre, moyenne

    def verifier_stabilisation(self, data, tolerance=0.5):
        """
        Vérifie si le signal est stabilisé

        Args:
            data: Données récentes
            tolerance: Tolérance pour considérer la stabilisation

        Returns:
            True si stabilisé
        """
        if len(data) < self.derniers_valeurs:
            return False

        derniers = list(data)[-self.derniers_valeurs:]
        moyenne = np.mean(derniers)
        ecart_type = np.std(derniers)

        return ecart_type < tolerance

    def rassembler_donnees(self):
        """Rassemble toutes les données mesurées"""
        return {
            'temps_ecoule': self.temps_ecoule,
            'debit': self.debit_massique,
            'freq_actuelle': self.frequence_actuelle,
            'pression': self.pression_pas,
            'ts2': self.ts2,
            'valeurs_sa32_1': self.valeurs_sa32_1,
            'valeurs_sa32_2': self.valeurs_sa32_2,
            'valeurs_pc10': self.valeurs_pc10,
            'voltage': self.voltage,
            'courant': self.courant,
            'p_elec': self.p_elec,
            'p_conduction': self.p_conduction,
            'p_air': self.p_air,
            'pertes_percent': self.pertes_thermiques_percent
        }

    def enregistrer_dans_fichier(self, donnees):
        """
        Enregistre les données dans le fichier CSV

        Args:
            donnees: Dictionnaire des données
        """
        if not self.enregistrer_donnees or not self.csv_writer:
            return

        try:
            # Calcul des pourcentages
            if self.p_elec > 0:
                percent_cond = (self.p_conduction / self.p_elec) * 100
                percent_air = (self.p_air / self.p_elec) * 100
                percent_pertes = 100 - percent_cond - percent_air
            else:
                percent_cond = 0
                percent_air = 0
                percent_pertes = 0

            row = [
                f"{self.temps_ecoule:.2f}",
                f"{self.debit_massique:.6f}",
                f"{self.frequence_actuelle:.2f}",
                f"{self.pression_pas:.2f}",
                f"{self.ts2:.2f}"
            ]

            # Ajout des températures (Ti, To, T)
            for val in self.valeurs_sa32_1:
                row.append(f"{val:.2f}")
            for val in self.valeurs_sa32_2:
                row.append(f"{val:.2f}")

            row.extend([
                f"{self.voltage:.2f}",
                f"{self.courant:.4f}",
                f"{self.p_elec:.2f}",
                f"{self.p_conduction:.2f}",
                f"{self.p_air:.2f}",
                f"{percent_cond:.2f}",
                f"{percent_air:.2f}",
                f"{percent_pertes:.2f}"
            ])

            self.csv_writer.writerow(row)
            self.csv_file.flush()

        except Exception as e:
            print(f"Erreur enregistrement données: {e}")

    def boucle_acquisition(self):
        """Boucle principale d'acquisition"""
        self.running = True
        self.start_time = time.time()

        # Index de fréquence
        freq_index = 0
        derniere_mise_a_jour_freq = time.time()

        print("Démarrage de l'acquisition...")

        while not self.stop and self.running:
            try:
                # Mise à jour du temps écoulé
                self.temps_ecoule = time.time() - self.start_time

                # Changement de fréquence si nécessaire
                if (self.frequences and
                    freq_index < len(self.frequences) and
                    time.time() - derniere_mise_a_jour_freq >= self.temps_entre_frequence):

                    self.regler_frequence_variateur(self.frequences[freq_index])
                    freq_index += 1
                    derniere_mise_a_jour_freq = time.time()

                # Acquisition des données SA32
                self.lire_sa32_1()
                self.lire_sa32_2()

                # Acquisition PC10
                self.lire_pc10()

                # Lecture température et alarme
                self.lire_temperature_mesuree_resistances()
                self.lire_temperature_consigne_configuree()
                self.lire_etat_alarme()

                # Lecture Ts2 et pression
                self.lire_temperature_sortie_debitmetre()
                self.lire_pression_statique()

                # Lecture débitmètre
                self.lire_donnees_debitmetre()

                # Lecture voltage et courant
                self.lire_voltage_courant()

                # Calcul du débit massique
                if len(self.valeurs_sa32_1) > 0:
                    t_moy = np.mean(self.valeurs_sa32_1[:5])  # Températures d'entrée
                else:
                    t_moy = 20.0

                self.debit_massique = self.calculer_debit_massique(
                    self.dp_pas,
                    self.pression_pas,
                    t_moy
                )

                # Calculs des puissances
                if len(self.valeurs_sa32_1) >= 5 and len(self.valeurs_sa32_2) >= 5:
                    # Températures moyennes
                    t_entree = np.mean(self.valeurs_sa32_1[:5])
                    ts1 = self.ts2
                    t_superieur = np.mean(self.valeurs_sa32_1[:5])
                    t_inferieur = np.mean(self.valeurs_sa32_2[:5])

                    # Puissance sur l'air
                    self.p_air = self.calculer_puissance_air(
                        self.debit_massique,
                        t_entree,
                        ts1
                    )

                    # Puissance de conduction
                    self.p_conduction = self.calculer_puissance_conduction(
                        t_superieur,
                        t_inferieur
                    )

                # Puissance électrique
                self.p_elec = self.calculer_puissance_electrique(
                    self.voltage,
                    self.courant
                )

                # Calcul des pertes
                if self.p_elec > 0:
                    self.pertes_thermiques_percent = (
                        (self.p_elec - self.p_air - self.p_conduction) / self.p_elec * 100
                    )

                # Rassembler et enregistrer
                donnees = self.rassembler_donnees()
                self.enregistrer_dans_fichier(donnees)

                # Mise à jour des historiques pour affichage
                self.data_buffer.append(donnees)

                # Affichage console
                print(f"[{self.temps_ecoule:.1f}s] "
                      f"Débit: {self.debit_massique:.6f} kg/s | "
                      f"Fréq: {self.frequence_actuelle:.1f} Hz | "
                      f"P_elec: {self.p_elec:.1f} W | "
                      f"P_air: {self.p_air:.1f} W | "
                      f"Pertes: {self.pertes_thermiques_percent:.1f}%")

                # Pause avant prochaine acquisition (ajuster selon besoin)
                time.sleep(0.5)

            except KeyboardInterrupt:
                print("\nArrêt demandé par l'utilisateur")
                break
            except Exception as e:
                print(f"Erreur dans boucle acquisition: {e}")
                import traceback
                traceback.print_exc()

        self.running = False
        print("Acquisition terminée")

    def demarrer(self, frequences=None, temps_entre_freq=60, nom_fichier='data.csv', enregistrer=True):
        """
        Démarre l'acquisition

        Args:
            frequences: Liste des fréquences à appliquer
            temps_entre_freq: Temps entre chaque changement de fréquence (s)
            nom_fichier: Nom du fichier d'enregistrement
            enregistrer: Activer l'enregistrement
        """
        self.frequences = frequences or []
        self.temps_entre_frequence = temps_entre_freq
        self.enregistrer_donnees = enregistrer

        # Initialisation
        if not self.initialiser_communications():
            print("Erreur d'initialisation des communications")
            return False

        if enregistrer:
            self.initialiser_fichier_enregistrement(nom_fichier)

        # Lancement de la boucle
        self.acquisition_thread = threading.Thread(target=self.boucle_acquisition)
        self.acquisition_thread.start()

        return True

    def arreter(self):
        """Arrête l'acquisition"""
        print("Arrêt de l'acquisition...")
        self.stop = True

        if self.acquisition_thread:
            self.acquisition_thread.join(timeout=5)

        # Fermeture des connexions
        for client in self.modbus_clients.values():
            try:
                client.close()
            except:
                pass

        if hasattr(self, 'serial_fc051'):
            try:
                self.serial_fc051.close()
            except:
                pass

        # Fermeture du fichier
        if self.csv_file:
            self.csv_file.close()

        print("Acquisition arrêtée")


def main():
    """Fonction principale"""
    print("="*60)
    print("Banc Solinov - Programme d'acquisition Python")
    print("Reproduction du programme LabVIEW")
    print("="*60)

    # Création de l'instance
    banc = BancSolinov(mode='Debug')  # Utiliser 'Run' pour mode réel

    # Configuration
    frequences = [20, 25, 30, 35, 40, 45, 50]  # Hz
    temps_entre_freq = 120  # secondes

    # Démarrage
    try:
        banc.demarrer(
            frequences=frequences,
            temps_entre_freq=temps_entre_freq,
            nom_fichier='solinov_data.csv',
            enregistrer=True
        )

        # Attente (Ctrl+C pour arrêter)
        print("\nAcquisition en cours... (Ctrl+C pour arrêter)")
        while banc.running:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nArrêt demandé")
    finally:
        banc.arreter()


if __name__ == '__main__':
    main()
