# Rive · Décisions de rapprochement

**22 février 2027 à 8 h UTC · Abidjan · FCFA**  
[Point du jour](../results/report-fr.md) · [English](assumptions-en.md) · [Fichiers sources](../fleet_dataset/) · [Détail des imputations](../results/allocations.csv)

> **Barème d’origine.** Ces notes datées reposent sur les tarifs fournis de 11 000 FCFA pour Economy et 14 000 FCFA pour Comfort. Après un changement de tarif, la commande `python3 results.py` actualise les rapports et les CSV. Ces notes conservent les chiffres initiaux pour comparaison.

Avant toute relance des comptes concernés, vérifier avec le bureau les paiements par des tiers, le code contesté, le reçu manquant et la panne déclarée. Aucun fonds n’a été transféré et aucune relance n’a été envoyée.

## Points à vérifier

| Élément constaté | Traitement retenu | Effet d’une décision différente |
| --- | --- | --- |
| **Versement non identifié** · Tanoh Emmanuel, le 13 février à 20 h 14, `T_DPBC2ZTDETKJLT`, 11 000. Aucun motif ni numéro enregistré. | Garder le versement en attente. Demander au chauffeur concerné la référence ou le reçu. | Une fois le lien établi, son solde baisse de 11 000. Les impayés diminuent dans la limite de sa dette. |
| **Code incohérent** · Le numéro enregistré de Doumbia Mamadou a envoyé 11 000 le 18 février à 19 h 26, `T_CRE6V6FWZLUZ6W`. Le motif indique LBP-03. Traoré a payé séparément à 22 h 42, `T_SQBEU9BR1N9ZVR`. | Créditer provisoirement LBP-13. Le nom, le numéro et les habitudes de paiement concordent. Vérifier avec les deux chauffeurs. | En suivant le motif, LBP-13 devrait 11 000 et LBP-03 aurait un avoir de 11 000. Les impayés passeraient à 332 000 sans changement du solde net. |
| **Tiers payeur de Konan** · Koffi Adjoua Marie, numéro finissant par 8945. Références explicites à LBP-04 les 5, 6 et 19 février, « Konan » les 8 et 10, motif vide les 9, 11, 12, 13, 18 et 20. | Affecter les onze versements de 11 000 à LBP-04. Le même numéro et la régularité des paiements justifient cette décision pour les six motifs vides. Le patronyme seul ne suffit pas à établir un lien avec LBP-09. | Suspendre les huit versements sans code porterait la dette de LBP-04 à 88 000, les impayés à 409 000 et les fonds en attente à 99 000. Pour les six motifs vides seuls, LBP-04 devrait 66 000. |
| **Tiers payeur d’Aka** · Diomande Yacouba, numéro finissant par 2717. Quatre mentions de LBP-19 les 3, 9, 10 et 15 février, puis « Christian » le 19. | Affecter les cinq versements de 11 000 à LBP-19. Faire confirmer les deux tiers payeurs par Aka et Konan avant de réutiliser ces liens. | En suspendant le paiement au seul prénom, LBP-19 devrait 11 000. |
| **Reçu manquant** · Le 18 février à 9 h 30, le bureau rapporte que LBP-05 dit avoir envoyé 11 000 la veille. | Aucune opération Wave correspondante le 17 février. Retenir les 17 versements de 8 000. Le paiement en attente du 13 est antérieur. Demander le justificatif et le rapprocher du compte Wave. | Un versement supplémentaire confirmé de 11 000 ramènerait la dette de LBP-05 de 68 000 à 57 000. |
| **Panne à confirmer** · DT-06, V-18 du 17 au 19 février. Aucun constat au garage. Chauffeur injoignable le 18. Yango indique respectivement 9, 10 et 13 courses. | Maintenir les trois échéances. Vérifier l’identité du conducteur et les justificatifs du garage avant de relancer. | Trois exonérations solderaient LBP-18 et ramèneraient les impayés à 288 000. |

Chaque variante modifie une seule hypothèse. Le calcul retenu distingue **321 000 d’impayés**, **30 000 d’avoir** et **11 000 en attente**.

## Dates, échéances et avoirs

- Appliquer les [règles de la flotte](../fleet_dataset/README.md) à l’heure d’Abidjan. Inclure le premier et le dernier jour des contrats et des affectations. Facturer du 1er au 21 février, du lundi au samedi. Inclure les versements jusqu’au 22 février à 8 h inclus. Les 14 000 reçus de LBP-20 à 7 h 41 min 12 s le 22 ont soldé le samedi 20. À minuit, il restait encore 335 000 d’impayés.
- Sur 378 journées potentielles (21 véhicules × 18 jours), six précèdent la mise en service de V-21 le 8 février. Le 11 février, V-09 est sans chauffeur. Cinq journées donnent lieu à exonération. **312 journées Economy × 11 000 + 54 journées Comfort × 14 000 = 4 188 000**.
- LBP-09 a rendu V-09 le 10 février. Compter neuf journées, le 10 inclus. Sa dette initiale de 44 000 et ses échéances de 99 000 diminuent des 38 000 reçus avant son départ puis des 10 000 reçus le 15 et des 10 000 reçus le 20. Il reste 85 000. LBP-21 commence le 12 sur un compte distinct avec huit journées dues. LBP-22 commence le 8 avec douze journées dues.
- Imputer d’abord chaque paiement sur la dette la plus ancienne, même si le motif cite une autre journée. Regrouper les dettes de janvier sur une échéance initiale. Utiliser tout avoir initial avant les nouveaux versements. Appliquer l’excédent aux échéances suivantes, puis conserver le reliquat en avoir. La date de paiement peut donc différer de la journée couverte.
- LBP-07 disposait de 12 000 d’avoir. Il a payé 15 000 par jour pendant 18 jours pour un tarif de 14 000. Conserver les 30 000 d’avoir tant que le contrat de rachat n’en précise pas l’affectation. L’avoir initial de 11 000 de LBP-17 couvre le 1er février.
- Les 22 000 versés le 6 février par LBP-03 couvrent les 5 et 6. Chacun des trois versements de 66 000 de LBP-06 couvre six jours. Les trois samedis à 16 000 de LBP-16 réduisent au total de 15 000 sa dette initiale de 33 000. LBP-10 a payé 9 000 le 11 et LBP-21 a payé 8 000 le 17. L’imputation par ancienneté reporte les écarts de 2 000 et 3 000 sur le 20 février.

## Immobilisations et contrôles Yango

La facturation tient compte de la journée entière. La disponibilité à 8 h s’apprécie séparément. V-06 a repris à 11 h le 3 février sans heure de début d’entretien connue. Le bureau signale V-15 à 9 h 05 ce jour-là et V-14 à 12 h 10 le 16 février. Ces signalements tardifs ne suffisent pas à établir la situation à 8 h.

| Journal | Justificatifs et décision |
| --- | --- |
| DT-01 · V-06 · 3 février | Véhicule rendu à 11 h après entretien. Neuf courses sur Yango. Journée due. |
| DT-02 · V-15 · 3–4 février | Plaque 4626 CB 01. Carte de transport absente du dossier de l’entreprise. Le bureau confirme la sortie de fourrière le 4 au soir et la reprise le 5. Aucune course les deux jours. Exonération de 22 000. |
| DT-03 · V-08 · 9–11 février | Réparation de l’embrayage sans date de fin dans le journal. Le 11 à 15 h 22, le bureau confirme la reprise le lendemain matin. Aucune course du 9 au 11, puis 17 courses le 12. Exonération de 33 000. Le garage est à la charge de l’entreprise. |
| DT-04 · V-01 · 14 février | Entretien un dimanche déjà exonéré. |
| DT-05 · V-14 · 16–18 février | Plaque 2940 FK 01. Le constat donne le chauffeur en tort. Maintenir les 33 000 dus malgré trois jours sans course. Aucun montant de réparation n’est documenté. |
| DT-06 · V-18 · 17–19 février | Voir la panne contestée ci-dessus. Le message du 20 indique que le véhicule fonctionne de nouveau. |
| LBP-11 · 15–20 février | Six jours sans course. Le message du 16 mentionne une maladie. Une absence personnelle reste facturable. Le 15 reste dû en l’absence de panne documentée. |

Les 376 lignes Yango représentent 5 679 courses et 13 066 700 de recettes brutes, dont 8 466 800 en espèces. Ces recettes servent uniquement à vérifier l’activité. Cinq chauffeurs ont travaillé le dimanche 21 février, sans échéance ce jour-là.

- L’identifiant Yango de LBP-19 manque au registre. Rattacher 21 lignes à la plaque 4443 PA 01 pendant son affectation, avec le nom concordant « Christian A. ». Vérifier l’identifiant `d680975d9bcf2213388e97eb42e88d51` avant de corriger le registre.
- LBP-05 totalise 405 courses, 940 100 de recettes brutes et au moins 14 heures en ligne les 3, 4, 9 et 13 février. Vérifier le maximum de 15,4 heures et discuter des versements partiels. Les heures en ligne ne permettent de conclure ni à une conduite continue ni à un revenu disponible.

## Contrôles des paiements

1. Ramener les numéros ivoiriens à dix chiffres en conservant le zéro initial. Vérifier les deux lignes déclarées, dont neuf paiements depuis le second numéro de LBP-10. Lire les codes LBP07 et LBP4. Vérifier tout payeur inconnu même avec un code. Les décisions particulières ci-dessus se limitent à cet export. Mettre les nouveaux conflits en attente.
2. Sur 328 lignes Wave, compter `T_BHGSGQ9S3I1Q9A` une seule fois. Les deux copies du 17 février ont le même solde après opération. Conserver les identifiants distincts ayant le même horaire, comme LBP-10 et LBP-17 le 5 février à 22 h 10 min 18 s.
3. Les deux versements de Sanogo de 14 000 le 5 février ont des identifiants distincts. Rattacher le remboursement `T_GAUEXFMOYWTX80` du 6 au second paiement, `T_49IIOJ767BH9VI` à 20 h 38 min 14 s. Garder les deux écritures de signes opposés pour les encaissements quotidiens. Seul le premier paiement couvre une échéance.
4. Isoler la caution de 100 000 d’Ehui du 11 février et les deux versements de caution de Zadi de 50 000 les 6 et 8 février. Le 8 février à 8 h, Zadi était à jour des échéances journalières, mais il manquait encore 50 000 de caution. Le solde est arrivé à 8 h 02 min 51 s. Vérifier l’heure de remise du véhicule. Les cautions plus anciennes ne figurent pas dans cette période.
5. Retenir uniquement les confirmations de **Caisse Bureau**. Les neuf versements en espèces de Bamba des 2, 4, 6, 10, 12, 13, 16, 19 et 20 février totalisent 163 000. Le 10 à 17 h 35, la correction de 20 000 remplace les 22 000 annoncés à 17 h 12. Ajouter les versements Wave de 22 000 le 9 et 11 000 le 18. Total crédité de 196 000.

## Exemples dans l’espace chauffeur, hors résultats de l’évaluation

Une fois connecté, le chauffeur retrouve sur son compte le même solde et les mêmes imputations que le gestionnaire. Les jours de retard expriment la dette en équivalent de journées au tarif applicable. Pour LBP-09, 85 000 ÷ 11 000 donnent **7,73 jours**, même après son départ.

- **Déclaration de paiement.** Si LBP-11 déclare avoir versé 11 000 FCFA au bureau, sa dette reste de 66 000 FCFA et les relances sont suspendues. Le gestionnaire vérifie le livre de caisse. La saisie d’un nouveau reçu vérifié ramène la dette à 55 000 FCFA et couvre le 15 février. Le rattachement de la déclaration à ce reçu confirme le rapprochement au chauffeur sans modifier à nouveau le solde. L’annulation du reçu rétablit la dette et rouvre le dossier. Un versement déclaré par Wave doit également être vérifié sur le relevé correspondant. Une contestation suspend les relances sans exonérer automatiquement le chauffeur.
- **Simulation de paiement.** Dans l’espace de test, le chauffeur peut simuler un versement Wave si son compte le permet. Le reçu reste dans cet espace. Aucun fonds ne circule et aucun message WhatsApp ne quitte Rive.
- **Exemple fictif de rachat.** Les fichiers fournis ne précisent aucune condition de rachat. Supposons que le gestionnaire fixe pour LBP-11 et V-11, dès le 1er février, un objectif de 1 000 000 FCFA et une part de 25 %. Les 132 000 FCFA imputés aux journées admissibles donnent **33 000 FCFA** de contribution. Un versement supplémentaire de 11 000 FCFA imputé au 15 février porte ce cumul à **35 750 FCFA**. Le suivi du rachat ne modifie pas la dette journalière.

Appliquer le pourcentage en vigueur le jour couvert. Additionner les versements partiels de cette journée après corrections et remboursements. Arrondir la contribution au franc inférieur et la plafonner au montant restant pour atteindre l’objectif. Exclure les cautions, les soldes initiaux, les avoirs inutilisés, les journées exonérées et les journées sur un autre véhicule. Une suspension ou une résiliation exclut les journées à compter de sa prise d’effet. Les versements tardifs peuvent encore couvrir les journées admissibles antérieures. Une hausse de l’objectif vaut uniquement pour la suite. Le chauffeur suivant ne reprend aucune contribution de son prédécesseur. Cet exemple ne garantit ni transfert de propriété, ni remboursement au départ, ni date de fin. Voir les [notes techniques en anglais](04-Implementation.md).

## Contrôles indépendants

| Contrôle | Rapprochement en FCFA |
| --- | ---: |
| Compte Wave, opérations de l’entreprise incluses | 1 250 000 au départ + 4 044 000 d’encaissements marchands + 500 000 de transfert − 235 000 de sorties − 14 000 remboursés − 42 790 de frais = **5 502 210** |
| Règlements Wave affectés | 4 044 000 − 200 000 de cautions − 11 000 en attente − 14 000 remboursés = **3 819 000** |
| Versements des chauffeurs | 3 819 000 par Wave + 163 000 en espèces au bureau = **3 982 000** |
| Total attendu avec janvier | 4 188 000 d’échéances + 108 000 de dettes initiales − 23 000 d’avoirs initiaux = **4 273 000** |
| Solde net | 4 273 000 − 3 982 000 = **291 000** = 321 000 d’impayés − 30 000 d’avoir |

Le solde de départ de Wave se déduit de la première opération. Les 327 soldes successifs concordent après dédoublonnage. L’entreprise supporte 40 440 de frais sur les encaissements et 2 350 sur les sorties. Les deux sorties correspondent à 185 000 pour le garage et 50 000 pour le bureau.

Un calcul indépendant sur les exports bruts a regroupé les versements par payeur, vérifié la correction de caisse et compté séparément les jours de contrat et les exonérations. Les [tests de régression](../tests/test_reconciliation.py) conservent les 22 soldes de contrôle et vérifient les encaissements quotidiens, les mouvements Wave, les imputations, les heures limites et l’isolation des simulations. Ils contrôlent la cohérence des décisions documentées. Le corrigé privé de l’évaluateur était indisponible.
