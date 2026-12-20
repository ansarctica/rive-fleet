# Rive · guide du matin

[Fiche pratique](quick-fr.pdf) · [Exemple de rapport](sample-fr.pdf) · [Ouvrir le bureau en ligne](https://rive-fleet.ansarctica.workers.dev/)

Lancez **Start Rive** pour utiliser le serveur local ou ouvrez **Rive.html** dans Chrome pour travailler hors ligne. Choisissez **FR**. Utilisez une seule copie et des données fictives. La date affichée en haut correspond à l’heure de clôture à Abidjan.

Sur [petit écran](manager-mobile-fr.png), touchez le menu près du logo Rive pour changer de rubrique. Le serveur local fonctionne sur cet ordinateur uniquement. Un téléphone distinct ne peut pas s’y connecter.

## À 8 h

1. Dans **Données**, sauvegardez le registre. Ouvrez **Actualiser les fichiers**. Sélectionnez les exports complets depuis le 1er février 2027, en UTF-8, avec les noms et colonnes d’origine. Les sources absentes restent en place. Cochez l’ajout de lignes Wave uniquement pour un extrait complémentaire. Les charges s’arrêtent la veille. Les paiements comptent jusqu’à l’heure de clôture incluse.
2. Si possible, saisissez les deux soldes lus sur le portail Wave. Cliquez sur **Prévisualiser**. Contrôlez les identifiants retirés, les comptes modifiés et la période couverte. Un calcul cohérent peut masquer une ligne manquante. Annulez en cas de doute. Justifiez les corrections et les journées sans activité. Confirmez la couverture avant d’avancer la date. Rapprochez régulièrement un relevé complet.
3. **Saisir un reçu** enregistre les espèces avec numéro unique, chauffeur, motif et heure réelle. **Importer la caisse** accepte une journée terminée à partir du 22 février. Comptez tous les reçus, y compris les cautions et les saisies manuelles du jour. Les neuf encaissements du groupe WhatsApp sont déjà intégrés. Pour chaque nouveau message, vérifiez le registre avant de saisir ou de clôturer.
4. Dans **Véhicules**, saisissez un arrêt en indiquant le déclarant et le justificatif. Créez une fiche par jour ou importez le registre complet. Annulez avec motif toute saisie locale qui ferait doublon. Dans **À vérifier**, comparez affectation, preuves du garage et courses Yango. Seules les journées entières perdues pour une cause extérieure au chauffeur ouvrent droit à exonération. Une ligne absente ne suffit pas.
5. Dans **Vue d’ensemble**, triez les comptes par solde, nom ou jours. **En retard** regroupe les comptes à relancer. **À vérifier** précise le motif de chaque vérification. **Reporté** indique la date de suivi. Relisez le texte avant de le copier. Aucun envoi automatique. Imprimez le **Rapport du jour** et sauvegardez la clôture.

Dans **Chauffeurs**, chaque compte a une seule situation. Un solde nul correspond à **À jour** et un solde négatif à **Avoir**. Le **Total à recouvrer** inclut les trois groupes dont le solde est positif. Si une vérification et un report sont en cours, **À vérifier** est prioritaire. Vous pouvez examiner les pièces pendant la suspension des relances.

## Du solde au justificatif

Cliquez sur **Total encaissé**, puis sur une journée du graphique. Dans **Versements**, ouvrez une date ou cherchez un nom, un montant ou un reçu. Filtrez par date ou par moyen de paiement. L’export inclut toute la sélection. Sur le calendrier d’un chauffeur, cliquez sur un jour pour retrouver les versements affectés. Un clic sur une affectation dans le reçu ramène à la journée concernée.

**Me le rappeler plus tard** enregistre une date et un motif. Les relances sont suspendues jusqu’à la clôture choisie. Un versement partiel maintient la pause. Le règlement intégral la supprime. Vous pouvez terminer le suivi en indiquant le motif. Les vérifications éventuelles restent obligatoires. Aucun message ne part à la date indiquée.

### Assistant Rive

Dans le registre actif, ouvrez [l’assistant](https://rive-fleet.ansarctica.workers.dev/#ask) depuis l’en-tête pour comparer la flotte ou depuis une fiche pour vous limiter à ce chauffeur. **Chaque clic sur Demander envoie la question à l’API payante d’OpenAI.** Utilisez uniquement des données fictives. Hors ligne ou lors de la consultation d’une clôture passée, repérez les comptes à vérifier dans la **Vue d’ensemble** et ouvrez le calendrier du chauffeur pour retrouver les versements.

1. [Ouvrez l’assistant pour LBP-09](https://rive-fleet.ansarctica.workers.dev/#ask/LBP-09/balance). Le lien sélectionne simplement le compte. Saisissez « Quel est le solde de LBP-09 ? » Ouvrez **Ce que voit OpenAI → Aperçu local de la question** pour examiner les données, les consignes et les liens sans rien envoyer à OpenAI.
2. Sélectionnez **Demander**. Le modèle rédige la réponse. Rive contrôle les chiffres et les références avant de l’afficher. Dans l’exemple, LBP-09 doit 85 000 FCFA. Vous pouvez fermer le panneau pendant l’analyse et revenir plus tard.
3. Demandez ensuite « Quel reçu couvre en partie la journée du 2 février ? Combien reste-t-il à payer pour cette journée ? » Ouvrez le reçu et la journée sous l’explication. Dans l’exemple, le versement du 20 février a couvert 3 000 FCFA du 2 février. Il reste 8 000 FCFA à payer. **Retour à la réponse** vous ramène au passage consulté. **Sources et références détaillées** présente chaque justificatif et les éventuelles consultations supplémentaires.

Pour une question isolée sur un solde, un code seul ou un lien vers une conversation, Rive peut limiter l’envoi aux éléments utiles et aux liens autorisés. L’aperçu les indique sous **Données exactes**. Le modèle ne peut alors consulter aucun autre élément du registre ou des messages. Dans une nouvelle conversation, essayez `LB-9` seul. L’assistant vous demande ce que vous souhaitez vérifier. Pour « Ouvre la conversation avec LB-9 », cliquez vous-même sur le lien. En cas de nom approché, vérifiez l’identité sur la fiche.

Pour une recherche plus large, le modèle peut partir d’un résumé et consulter d’autres éléments du périmètre choisi. Comparez les **Données envoyées au départ** avec **Toutes les données accessibles** dans l’aperçu. Pour transmettre directement le dossier complet, cochez **Ce que voit OpenAI → Envoyer toutes les données du périmètre dès le départ** pour cette question. Votre sélection de textes et de messages reste inchangée.

Depuis l’en-tête, ouvrez **Exemples d’analyses de la flotte**. Modifiez une question avant de l’envoyer. Essayez « Donne le top 5 des chauffeurs par recettes la semaine dernière et trace les courses par jour pour la flotte. » Cliquez sur une barre pour ouvrir la fiche ou la journée. Les recettes brutes Yango s’entendent avant frais. Sans relevé, on ignore combien de courses le chauffeur a effectuées. Les versements suivent les dates de comptabilisation, remboursements déduits. À la clôture du 22 février à 8 h GMT, la semaine dernière va du 15 au 21 février. Les sept derniers jours vont du 16 au 22.

Pour vérifier une [journée de la flotte](ask-rive-day-fr.png) ou un motif d’arrêt, ouvrez la référence, puis **Détail des journées**. Chaque ligne indique le montant dû ou exonéré, les courses et les recettes brutes disponibles. Sélectionnez la ligne pour ouvrir la journée du chauffeur. En l’absence de relevé Yango, le nombre de courses reste inconnu.

Essayez « Si LBP-11 verse 20 000 FCFA maintenant, combien lui restera-t-il à payer ? » Le calcul affecte le versement hypothétique aux dettes les plus anciennes. Le solde réel et les reçus restent inchangés. Vérifiez l’explication à l’aide des justificatifs. Une somme annoncée dans un message peut encore manquer au registre. Vous gardez la main sur l’ouverture des liens, la simulation d’envoi et les décisions.

Vous pouvez lancer jusqu’à trois analyses indépendantes à la fois. Tant qu’une réponse est en attente, toute nouvelle question de cette conversation part sans historique. Ensuite, vous pouvez reprendre le dernier échange indépendant ayant abouti. L’onglet conserve jusqu’à quatre échanges pour le même périmètre et la même version du registre. Décochez **Joindre les échanges précédents** pour les exclure ou choisissez **Effacer** pour les supprimer.

L’assistant utilise **GPT‑6 Luna** avec un niveau de raisonnement élevé. Il demande le mode Fast et peut utiliser le mode Standard pour respecter le budget. En cas d’échec des contrôles, Rive peut demander une correction payante dans la limite de 0,10 USD par question. Si la vérification échoue encore, Rive rejette la réponse. Tous les utilisateurs de la démo hébergée partagent un budget de 1,00 USD par jour. Le compteur quotidien revient à zéro à minuit UTC. Consultez le [guide de configuration et de suivi des dépenses](../README.md#setup-and-limits).

## Lire les messages et répondre

Ouvrez **Messages** dans le menu principal. Parcourez les derniers échanges ou utilisez la recherche. **À répondre** affiche les chauffeurs qui attendent une réponse. **À vérifier** affiche les conversations avec un dossier ouvert. Pour répondre, ouvrez la conversation privée. Pour écrire en premier, choisissez un nom sous **Chauffeurs sans conversation**. En cas de suspension des relances, Rive limite les actions disponibles. Les réponses du chauffeur partent de son application. Le groupe interne permet toujours de simuler un message de la caisse ou des opérations. Aucun message ne part sur WhatsApp.

Le chauffeur n’a pas à déclarer chaque paiement. Pour **Wave**, contrôlez le relevé de l’entreprise. Pour les **espèces**, la caisse de Yopougon signale les encaissements dans le groupe interne. Recherchez **WA-11** dans ce groupe. La caisse a corrigé le montant de 22 000 à 20 000 F. Vérifiez le registre et comptabilisez une seule fois les 20 000 F.

Le bouton **Paiement manquant ?** permet au chauffeur de prévenir le bureau. La relance est suspendue pendant la vérification et le solde reste inchangé. Pour un essai, choisissez **Relance → Simuler l’envoi WhatsApp** sur un compte, puis ouvrez **Messages** côté chauffeur.

L’option **Inclure tous les textes sources** joint les échanges, les expéditeurs, les notes et les libellés pour une question. À l’échelle de la flotte, elle inclut toutes les conversations privées, le groupe interne, les justificatifs et le journal. Depuis un compte, elle se limite aux messages privés du chauffeur, aux notes et aux libellés qui le concernent. Les réponses précédentes peuvent reprendre des éléments déjà transmis. Vérifiez l’aperçu avant l’envoi.

Avec **Analyser avec Rive**, vous pouvez joindre jusqu’à 12 messages pour une seule question. L’expéditeur, la date et le texte sélectionnés peuvent être traités en ligne. Utilisez uniquement des données fictives.

## Essayer l’espace chauffeur

Lancez **Start Rive**. Le [bureau](http://127.0.0.1:8471/) s’ouvre directement. **Toute personne sur cet ordinateur peut modifier le registre et ouvrir n’importe quel compte chauffeur.** Utilisez un poste de confiance et des données fictives. Le fichier autonome est réservé à la gestion.

1. Dans l’en-tête, choisissez **Chauffeurs** pour ouvrir [l’espace chauffeur](http://127.0.0.1:8471/driver).
2. Recherchez **Koné Adama** ou **LBP-11** et sélectionnez son compte. Le solde est le même qu’au bureau.
3. Côté chauffeur, ouvrez **Détail du solde**. Touchez un reçu pour voir les journées couvertes, puis une journée pour consulter les versements affectés. Le point d’interrogation donne accès aux questions fréquentes. Dans **Messages**, vous pouvez écrire au bureau, contester un montant ou signaler un paiement déjà effectué.
4. Simulez un paiement Wave de 11 000 F pour LBP-11. Le solde passe de 66 000 à 55 000 F dans les deux vues. Le reçu couvre le 15 février. Cette option est masquée durant une vérification. Aucun transfert réel.
5. Si le chauffeur signale un paiement manquant, contrôlez le relevé ou la caisse dans **À vérifier**. Saisissez une seule fois tout nouveau reçu de caisse vérifié. Rattachez le reçu à la déclaration ou rejetez-la avec un motif. Le chauffeur voit le résultat dans **Messages**. Les notes restent au bureau. Pendant une vérification, utilisez l’accusé de réception prévu. Traitez séparément toute correction liée à une contestation.
6. Dans **Véhicules → V-11 → Rachat du véhicule**, saisissez uniquement des conditions fictives. Pour LBP-11, testez un objectif de 1 000 000 F et une part de 25 % à partir du 1er février. Le cumul de 33 000 F passe à 35 750 F après le paiement simulé. Côté chauffeur, **Véhicule** présente le détail par jour. Une modification prend effet à une date ultérieure. Une suspension exclut les nouvelles journées. La clôture est définitive.
7. Touchez les initiales puis **Changer de chauffeur** pour fermer la session et revenir à la liste. Après une coupure, vérifiez le solde. Si le formulaire est resté ouvert, réessayez avec les mêmes données. Consultez les reçus avant de lancer un nouveau paiement.

## En cas d’écart

- **Wave en attente** · Attendez la confirmation du prestataire et importez le relevé complet à jour. Ne créez pas de reçu de caisse.
- **Assurance** · Dans Véhicules, contrôlez les dates manquantes, dépassées ou arrivant à échéance sous 30 jours. Vérifiez la disponibilité du véhicule avec le responsable.
- **Versement déclaré** · Demandez le reçu. Confirmez l’identifiant Wave crédité ou rejetez la déclaration après vérification. Une note laisse le dossier ouvert. Le versement de Tanoh du 13 février ne suffit pas à prouver celui déclaré pour le 17.
- **Compte ou montant erroné** · Ouvrez le reçu. Corrigez ou suspendez l’écriture initiale. Annulez un reçu manuel avec motif puis utilisez un numéro neuf. Corrigez le montant Wave à la source. Rouvrez un dossier traité pour annuler la décision.
- **Payeur tiers** · Vérifiez le numéro et le code avec le chauffeur. Suspendez un seul reçu ou les reçus sans code. Rétablissez chaque reçu après contrôle.
- **Caution** · Contrôlez séparément le montant et l’heure de remise des clés. Le dernier versement de LBP-22 est arrivé à 8 h 02 min 51 s le jour de son entrée.
- **Version dépassée** · Actualisez la page et vérifiez le compte avant de recommencer. Dans **Données**, restaurez uniquement vos propres sauvegardes. Le fichier autonome et le serveur ont des registres séparés.

## Exercices sur les fichiers fournis

Sauvegardez d’abord. À la clôture d’origine, importez [le complément Wave](../examples/wave_business_transactions.csv) en cochant l’ajout des lignes Wave. LBP-09 passe de 85 000 à 84 000 FCFA. Les impayés passent à 320 000 FCFA. Une deuxième importation ne change rien. Restaurez la sauvegarde.

Pour un deuxième exercice, avancez la clôture au 23 février à 8 h. Pour ce test seulement, supposez que Wave n’a reçu aucun nouveau paiement. Indiquez ce motif et confirmez la période. Importez [la caisse](../examples/cash.csv) et contrôlez les 19 000 FCFA. L’absence du nouveau fichier Yango déclenche une alerte. La clôture reste provisoire. Restaurez la sauvegarde après l’essai.

Dans **Données → Simulation Wave**, choisissez **Rejouer** pour répéter la dernière notification. Le solde reste inchangé. **Rembourser** annule le dernier versement simulé dans les deux vues.
